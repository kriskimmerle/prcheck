#!/usr/bin/env python3
"""
prcheck - Pull Request Readiness Checker

Check if your branch is ready to become a PR. Zero dependencies.

Checks:
  PR01 - No WIP/fixup/squash commits
  PR02 - Commit messages follow conventions
  PR03 - Branch is up to date with target
  PR04 - No merge conflicts
  PR05 - Changes have corresponding tests
  PR06 - No TODO/FIXME introduced in diff
  PR07 - No debug code in diff
  PR08 - Reasonable number of files changed
  PR09 - No large files added
  PR10 - No secrets in diff
  PR11 - Has meaningful commits (not just 1-word)
  PR12 - Branch name follows conventions
  PR13 - No console.log/print statements in diff
  PR14 - Diff is reviewable size

Usage:
  prcheck                        Check current branch
  prcheck --target main          Check against specific target
  prcheck --check                Exit non-zero if not ready
  prcheck --json                 Output JSON format
"""

import sys
import os
import re
import json
import argparse
import subprocess
from typing import Dict, List, Tuple, Set, Any, Optional
from dataclasses import dataclass, field
from pathlib import Path

__version__ = "1.0.0"

# Severity levels
CRITICAL = "critical"
HIGH = "high"
MEDIUM = "medium"
LOW = "low"
INFO = "info"

SEVERITY_ORDER = {CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3, INFO: 4}

@dataclass
class Check:
    rule: str
    name: str
    passed: bool
    message: str
    severity: str
    details: str = ""

@dataclass
class PRCheckResult:
    branch: str
    target: str
    checks: List[Check] = field(default_factory=list)
    ready: bool = True
    stats: Dict[str, Any] = field(default_factory=dict)


class PRChecker:
    """Checks if a branch is ready for PR."""
    
    def __init__(self, repo_path: str = ".", target_branch: str = None):
        self.repo_path = Path(repo_path).resolve()
        self.target_branch = target_branch
        self.checks: List[Check] = []
        self.stats = {
            "commits": 0,
            "files_changed": 0,
            "insertions": 0,
            "deletions": 0,
        }
        
        # Will be populated
        self.current_branch: str = ""
        self.default_branch: str = "main"
        self.commits: List[Dict[str, str]] = []
        self.diff_content: str = ""
    
    def add_check(self, rule: str, name: str, passed: bool, message: str,
                  severity: str, details: str = ""):
        """Add a check result."""
        self.checks.append(Check(
            rule=rule,
            name=name,
            passed=passed,
            message=message,
            severity=severity,
            details=details
        ))
    
    def run_git(self, *args) -> Tuple[bool, str]:
        """Run a git command and return (success, output)."""
        try:
            result = subprocess.run(
                ["git"] + list(args),
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                timeout=30
            )
            return result.returncode == 0, result.stdout.strip()
        except Exception as e:
            return False, str(e)
    
    def run_checks(self, skip_rules: Set[str] = None) -> PRCheckResult:
        """Run all PR readiness checks."""
        skip = skip_rules or set()
        
        # Get branch info
        success, self.current_branch = self.run_git("rev-parse", "--abbrev-ref", "HEAD")
        if not success:
            self.add_check("PR00", "Git repository", False, 
                          "Not a git repository", CRITICAL)
            return self._build_result()
        
        # Determine target branch
        if not self.target_branch:
            # Try to detect default branch
            success, remote_head = self.run_git("symbolic-ref", "refs/remotes/origin/HEAD")
            if success:
                self.default_branch = remote_head.split("/")[-1]
            self.target_branch = self.default_branch
        
        # Get commits between target and current
        self._load_commits()
        self._load_diff()
        
        # Run checks
        if "PR01" not in skip:
            self._check_wip_commits()
        if "PR02" not in skip:
            self._check_commit_messages()
        if "PR03" not in skip:
            self._check_branch_up_to_date()
        if "PR04" not in skip:
            self._check_merge_conflicts()
        if "PR05" not in skip:
            self._check_test_coverage()
        if "PR06" not in skip:
            self._check_todo_in_diff()
        if "PR07" not in skip:
            self._check_debug_code()
        if "PR08" not in skip:
            self._check_files_changed()
        if "PR09" not in skip:
            self._check_large_files()
        if "PR10" not in skip:
            self._check_secrets_in_diff()
        if "PR11" not in skip:
            self._check_meaningful_commits()
        if "PR12" not in skip:
            self._check_branch_name()
        if "PR13" not in skip:
            self._check_console_statements()
        if "PR14" not in skip:
            self._check_diff_size()
        
        return self._build_result()
    
    def _load_commits(self):
        """Load commits between target and current branch."""
        success, output = self.run_git(
            "log", f"{self.target_branch}..HEAD",
            "--pretty=format:%H|%s|%an"
        )
        
        if success and output:
            for line in output.splitlines():
                parts = line.split("|", 2)
                if len(parts) >= 2:
                    self.commits.append({
                        "hash": parts[0],
                        "subject": parts[1],
                        "author": parts[2] if len(parts) > 2 else ""
                    })
        
        self.stats["commits"] = len(self.commits)
    
    def _load_diff(self):
        """Load diff between target and current branch."""
        success, self.diff_content = self.run_git(
            "diff", f"{self.target_branch}...HEAD"
        )
        
        # Get stats
        success, stats = self.run_git(
            "diff", f"{self.target_branch}...HEAD", "--stat"
        )
        
        if success and stats:
            lines = stats.splitlines()
            if lines:
                # Last line usually has summary
                summary = lines[-1]
                
                # Parse "X files changed, Y insertions(+), Z deletions(-)"
                files_match = re.search(r'(\d+) files? changed', summary)
                ins_match = re.search(r'(\d+) insertions?\(\+\)', summary)
                del_match = re.search(r'(\d+) deletions?\(-\)', summary)
                
                if files_match:
                    self.stats["files_changed"] = int(files_match.group(1))
                if ins_match:
                    self.stats["insertions"] = int(ins_match.group(1))
                if del_match:
                    self.stats["deletions"] = int(del_match.group(1))
    
    def _check_wip_commits(self):
        """PR01 - Check for WIP/fixup/squash commits."""
        wip_patterns = [
            re.compile(r'^(WIP|wip|Wip)\b'),
            re.compile(r'^fixup!'),
            re.compile(r'^squash!'),
            re.compile(r'^amend!'),
            re.compile(r'\bDO NOT MERGE\b', re.IGNORECASE),
            re.compile(r'\bWORK IN PROGRESS\b', re.IGNORECASE),
        ]
        
        wip_commits = []
        for commit in self.commits:
            subject = commit["subject"]
            for pattern in wip_patterns:
                if pattern.search(subject):
                    wip_commits.append(subject[:50])
                    break
        
        if wip_commits:
            self.add_check(
                "PR01", "No WIP commits", False,
                f"Found {len(wip_commits)} WIP/fixup commit(s)",
                HIGH,
                f"Commits: {', '.join(wip_commits[:3])}"
            )
        else:
            self.add_check(
                "PR01", "No WIP commits", True,
                "No WIP or fixup commits found",
                HIGH
            )
    
    def _check_commit_messages(self):
        """PR02 - Check commit message conventions."""
        issues = []
        
        # Conventional commit pattern (optional)
        conventional = re.compile(
            r'^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\(.+\))?:\s*.+'
        )
        
        for commit in self.commits:
            subject = commit["subject"]
            
            # Check for empty or very short subjects
            if len(subject) < 10:
                issues.append(f"Too short: '{subject}'")
            
            # Check for lowercase start (warning only)
            elif not subject[0].isupper() and not conventional.match(subject):
                # Only flag if not using conventional commits
                pass
            
            # Check for period at end (minor style)
            # Don't enforce this
        
        if issues:
            self.add_check(
                "PR02", "Commit message quality", False,
                f"{len(issues)} commit message issue(s)",
                LOW,
                f"Issues: {'; '.join(issues[:3])}"
            )
        else:
            self.add_check(
                "PR02", "Commit message quality", True,
                "Commit messages look good",
                LOW
            )
    
    def _check_branch_up_to_date(self):
        """PR03 - Check if branch is up to date with target."""
        # Fetch latest (optional - might fail without network)
        self.run_git("fetch", "origin", self.target_branch)
        
        # Check if target has commits not in current branch
        success, behind = self.run_git(
            "rev-list", "--count", f"HEAD..origin/{self.target_branch}"
        )
        
        if success:
            behind_count = int(behind) if behind.isdigit() else 0
            
            if behind_count > 0:
                self.add_check(
                    "PR03", "Branch up to date", False,
                    f"Branch is {behind_count} commit(s) behind {self.target_branch}",
                    MEDIUM,
                    f"Run: git rebase origin/{self.target_branch}"
                )
            else:
                self.add_check(
                    "PR03", "Branch up to date", True,
                    f"Branch is up to date with {self.target_branch}",
                    MEDIUM
                )
        else:
            self.add_check(
                "PR03", "Branch up to date", True,
                "Could not check (no remote access)",
                MEDIUM
            )
    
    def _check_merge_conflicts(self):
        """PR04 - Check for unresolved merge conflicts."""
        conflict_markers = ["<<<<<<<", "=======", ">>>>>>>"]
        
        conflicts_found = []
        
        # Check in diff for conflict markers
        for line in self.diff_content.splitlines():
            if line.startswith("+"):
                for marker in conflict_markers:
                    if marker in line:
                        conflicts_found.append(line[:50])
                        break
        
        # Also check working directory
        success, status = self.run_git("status", "--porcelain")
        if success:
            for line in status.splitlines():
                if line.startswith("UU") or line.startswith("AA"):
                    conflicts_found.append(line)
        
        if conflicts_found:
            self.add_check(
                "PR04", "No merge conflicts", False,
                f"Found {len(conflicts_found)} potential conflict(s)",
                CRITICAL,
                "Resolve conflicts before creating PR"
            )
        else:
            self.add_check(
                "PR04", "No merge conflicts", True,
                "No merge conflicts detected",
                CRITICAL
            )
    
    def _check_test_coverage(self):
        """PR05 - Check if changes have corresponding tests."""
        # Look at files changed
        success, files = self.run_git(
            "diff", f"{self.target_branch}...HEAD", "--name-only"
        )
        
        if not success:
            self.add_check(
                "PR05", "Test coverage", True,
                "Could not determine files changed",
                MEDIUM
            )
            return
        
        changed_files = files.splitlines()
        
        # Categorize files
        source_files = []
        test_files = []
        
        for f in changed_files:
            if f.endswith('.py'):
                name = Path(f).name
                if name.startswith("test_") or name.endswith("_test.py"):
                    test_files.append(f)
                elif not f.startswith("test") and "__pycache__" not in f:
                    source_files.append(f)
        
        if source_files and not test_files:
            self.add_check(
                "PR05", "Test coverage", False,
                f"{len(source_files)} source file(s) changed but no tests",
                MEDIUM,
                f"Changed: {', '.join(source_files[:3])}"
            )
        else:
            self.add_check(
                "PR05", "Test coverage", True,
                f"{len(test_files)} test file(s) in changes",
                MEDIUM
            )
    
    def _check_todo_in_diff(self):
        """PR06 - Check for TODO/FIXME introduced in diff."""
        patterns = [
            re.compile(r'\bTODO\b', re.IGNORECASE),
            re.compile(r'\bFIXME\b', re.IGNORECASE),
            re.compile(r'\bXXX\b'),
            re.compile(r'\bHACK\b', re.IGNORECASE),
        ]
        
        todos_added = []
        
        for line in self.diff_content.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                for pattern in patterns:
                    if pattern.search(line):
                        todos_added.append(line[1:40])
                        break
        
        if todos_added:
            self.add_check(
                "PR06", "No new TODOs", False,
                f"{len(todos_added)} TODO/FIXME added",
                LOW,
                f"Examples: {'; '.join(todos_added[:2])}"
            )
        else:
            self.add_check(
                "PR06", "No new TODOs", True,
                "No TODO/FIXME introduced",
                LOW
            )
    
    def _check_debug_code(self):
        """PR07 - Check for debug code in diff."""
        patterns = [
            (re.compile(r'\bbreakpoint\s*\(\s*\)'), "breakpoint()"),
            (re.compile(r'\bpdb\.set_trace\s*\(\s*\)'), "pdb.set_trace()"),
            (re.compile(r'\bipdb\.set_trace\s*\(\s*\)'), "ipdb.set_trace()"),
            (re.compile(r'\bdebugger\b'), "debugger"),
        ]
        
        debug_found = []
        
        for line in self.diff_content.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                # Skip comments
                stripped = line[1:].strip()
                if stripped.startswith("#") or stripped.startswith("//"):
                    continue
                
                for pattern, name in patterns:
                    if pattern.search(line):
                        debug_found.append(name)
                        break
        
        if debug_found:
            self.add_check(
                "PR07", "No debug code", False,
                f"Debug code found: {', '.join(set(debug_found))}",
                HIGH,
                "Remove debug statements before merging"
            )
        else:
            self.add_check(
                "PR07", "No debug code", True,
                "No debug code found in changes",
                HIGH
            )
    
    def _check_files_changed(self):
        """PR08 - Check for reasonable number of files changed."""
        num_files = self.stats["files_changed"]
        
        if num_files > 50:
            self.add_check(
                "PR08", "Reasonable scope", False,
                f"{num_files} files changed (consider splitting PR)",
                MEDIUM,
                "Large PRs are harder to review"
            )
        elif num_files > 20:
            self.add_check(
                "PR08", "Reasonable scope", True,
                f"{num_files} files changed (on the larger side)",
                MEDIUM
            )
        else:
            self.add_check(
                "PR08", "Reasonable scope", True,
                f"{num_files} files changed",
                MEDIUM
            )
    
    def _check_large_files(self):
        """PR09 - Check for large files added."""
        # Get list of added/modified files with sizes
        success, files = self.run_git(
            "diff", f"{self.target_branch}...HEAD", "--name-only", "--diff-filter=A"
        )
        
        if not success:
            self.add_check(
                "PR09", "No large files", True,
                "Could not check file sizes",
                MEDIUM
            )
            return
        
        large_files = []
        binary_files = []
        
        for f in files.splitlines():
            if not f:
                continue
            
            file_path = self.repo_path / f
            if file_path.exists():
                size = file_path.stat().st_size
                
                # Check for binary files
                if any(f.endswith(ext) for ext in ['.exe', '.dll', '.so', '.dylib', '.zip', '.tar', '.gz', '.jar']):
                    binary_files.append(f)
                
                # Check for large files (> 1MB)
                if size > 1_000_000:
                    large_files.append(f"{f} ({size // 1000}KB)")
        
        issues = []
        if large_files:
            issues.append(f"Large: {', '.join(large_files[:2])}")
        if binary_files:
            issues.append(f"Binary: {', '.join(binary_files[:2])}")
        
        if issues:
            self.add_check(
                "PR09", "No large files", False,
                "; ".join(issues),
                MEDIUM,
                "Consider using Git LFS for large/binary files"
            )
        else:
            self.add_check(
                "PR09", "No large files", True,
                "No large or binary files added",
                MEDIUM
            )
    
    def _check_secrets_in_diff(self):
        """PR10 - Check for secrets in diff."""
        patterns = [
            (re.compile(r'AKIA[0-9A-Z]{16}'), "AWS Key"),
            (re.compile(r'ghp_[a-zA-Z0-9]{36}'), "GitHub PAT"),
            (re.compile(r'sk-[a-zA-Z0-9]{48}'), "OpenAI Key"),
            (re.compile(r'sk-ant-[a-zA-Z0-9_-]+'), "Anthropic Key"),
            (re.compile(r'-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----'), "Private Key"),
            (re.compile(r'password\s*=\s*["\'][^"\']+["\']', re.IGNORECASE), "Hardcoded Password"),
            (re.compile(r'api[_-]?key\s*=\s*["\'][a-zA-Z0-9_-]{20,}["\']', re.IGNORECASE), "API Key"),
        ]
        
        secrets_found = []
        
        for line in self.diff_content.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                for pattern, name in patterns:
                    if pattern.search(line):
                        secrets_found.append(name)
                        break
        
        if secrets_found:
            self.add_check(
                "PR10", "No secrets", False,
                f"Potential secrets found: {', '.join(set(secrets_found))}",
                CRITICAL,
                "Remove secrets and rotate any exposed credentials"
            )
        else:
            self.add_check(
                "PR10", "No secrets", True,
                "No secrets detected in changes",
                CRITICAL
            )
    
    def _check_meaningful_commits(self):
        """PR11 - Check for meaningful commit messages."""
        trivial_patterns = [
            re.compile(r'^fix$', re.IGNORECASE),
            re.compile(r'^update$', re.IGNORECASE),
            re.compile(r'^changes?$', re.IGNORECASE),
            re.compile(r'^stuff$', re.IGNORECASE),
            re.compile(r'^wip$', re.IGNORECASE),
            re.compile(r'^\.+$'),
            re.compile(r'^-+$'),
            re.compile(r'^test$', re.IGNORECASE),
        ]
        
        trivial_commits = []
        
        for commit in self.commits:
            subject = commit["subject"].strip()
            for pattern in trivial_patterns:
                if pattern.match(subject):
                    trivial_commits.append(subject)
                    break
        
        if trivial_commits:
            self.add_check(
                "PR11", "Meaningful commits", False,
                f"{len(trivial_commits)} trivial commit message(s)",
                LOW,
                f"Examples: {', '.join(trivial_commits[:3])}"
            )
        else:
            self.add_check(
                "PR11", "Meaningful commits", True,
                "Commit messages are meaningful",
                LOW
            )
    
    def _check_branch_name(self):
        """PR12 - Check branch naming conventions."""
        branch = self.current_branch
        
        # Common patterns
        good_patterns = [
            re.compile(r'^(feature|feat|fix|bugfix|hotfix|chore|docs|refactor|test)/'),
            re.compile(r'^[a-z0-9]+-[a-z0-9-]+$'),  # ticket-description
            re.compile(r'^[a-z][a-z0-9_/-]+$'),  # general lowercase
        ]
        
        bad_patterns = [
            (re.compile(r'^(main|master|develop|dev)$'), "default branch"),
            (re.compile(r'\s'), "contains spaces"),
            (re.compile(r'[A-Z]'), "contains uppercase"),
        ]
        
        issues = []
        for pattern, issue in bad_patterns:
            if pattern.search(branch):
                issues.append(issue)
        
        if branch in ("main", "master", "develop"):
            self.add_check(
                "PR12", "Branch naming", False,
                f"On {branch} branch - create a feature branch",
                HIGH,
                "PRs should come from feature branches"
            )
        elif issues:
            self.add_check(
                "PR12", "Branch naming", True,
                f"Branch '{branch}' ({', '.join(issues)})",
                INFO
            )
        else:
            self.add_check(
                "PR12", "Branch naming", True,
                f"Branch name '{branch}' looks good",
                INFO
            )
    
    def _check_console_statements(self):
        """PR13 - Check for console.log/print statements in diff."""
        patterns = [
            re.compile(r'\bconsole\.(log|warn|error|info)\s*\('),
            re.compile(r'^\+\s*print\s*\('),
        ]
        
        found = []
        
        for line in self.diff_content.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                # Skip comments
                stripped = line[1:].strip()
                if stripped.startswith("#") or stripped.startswith("//"):
                    continue
                
                for pattern in patterns:
                    if pattern.search(line):
                        found.append(stripped[:40])
                        break
        
        if found:
            self.add_check(
                "PR13", "No console output", False,
                f"{len(found)} console/print statement(s) added",
                LOW,
                "Consider using proper logging"
            )
        else:
            self.add_check(
                "PR13", "No console output", True,
                "No console.log/print statements added",
                LOW
            )
    
    def _check_diff_size(self):
        """PR14 - Check if diff is reviewable size."""
        total_lines = self.stats["insertions"] + self.stats["deletions"]
        
        if total_lines > 1000:
            self.add_check(
                "PR14", "Reviewable size", False,
                f"{total_lines} lines changed (hard to review)",
                MEDIUM,
                "Consider splitting into smaller PRs"
            )
        elif total_lines > 500:
            self.add_check(
                "PR14", "Reviewable size", True,
                f"{total_lines} lines changed (large but manageable)",
                MEDIUM
            )
        else:
            self.add_check(
                "PR14", "Reviewable size", True,
                f"{total_lines} lines changed",
                MEDIUM
            )
    
    def _build_result(self) -> PRCheckResult:
        """Build the final result."""
        failed_critical = any(
            c for c in self.checks 
            if not c.passed and c.severity in (CRITICAL, HIGH)
        )
        
        return PRCheckResult(
            branch=self.current_branch,
            target=self.target_branch or self.default_branch,
            checks=self.checks,
            ready=not failed_critical,
            stats=self.stats
        )


def print_results(result: PRCheckResult, verbose: bool = False):
    """Print results to stdout."""
    print(f"\n🔍 PR Check: {result.branch} → {result.target}")
    print(f"   Commits: {result.stats['commits']} | Files: {result.stats['files_changed']}")
    print(f"   Changes: +{result.stats['insertions']} / -{result.stats['deletions']}")
    print("=" * 50)
    
    for check in result.checks:
        icon = "✅" if check.passed else "❌"
        severity_icon = {
            CRITICAL: "🔴",
            HIGH: "🟠",
            MEDIUM: "🟡",
            LOW: "🔵",
            INFO: "⚪"
        }.get(check.severity, "⚪")
        
        print(f"{icon} [{check.rule}] {check.name}")
        print(f"   {severity_icon} {check.message}")
        if verbose and check.details:
            print(f"   💡 {check.details}")
    
    print("=" * 50)
    passed = sum(1 for c in result.checks if c.passed)
    print(f"📊 {passed}/{len(result.checks)} checks passed")
    
    if result.ready:
        print("\n🎉 Ready for PR!")
    else:
        print("\n⚠️  Not ready - fix issues above first")


def output_json(result: PRCheckResult):
    """Output results as JSON."""
    output = {
        "branch": result.branch,
        "target": result.target,
        "ready": result.ready,
        "stats": result.stats,
        "checks": [
            {
                "rule": c.rule,
                "name": c.name,
                "passed": c.passed,
                "message": c.message,
                "severity": c.severity,
                "details": c.details
            }
            for c in result.checks
        ]
    }
    print(json.dumps(output, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Pull Request Readiness Checker",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Checks:
  PR01  No WIP/fixup commits (HIGH)
  PR02  Commit message quality (LOW)
  PR03  Branch up to date (MEDIUM)
  PR04  No merge conflicts (CRITICAL)
  PR05  Changes have tests (MEDIUM)
  PR06  No TODO/FIXME added (LOW)
  PR07  No debug code (HIGH)
  PR08  Reasonable file count (MEDIUM)
  PR09  No large files (MEDIUM)
  PR10  No secrets in diff (CRITICAL)
  PR11  Meaningful commits (LOW)
  PR12  Branch naming (INFO)
  PR13  No console output (LOW)
  PR14  Reviewable size (MEDIUM)

Examples:
  prcheck
  prcheck --target main
  prcheck --check
  prcheck --skip PR06,PR13
        """
    )
    
    parser.add_argument("path", nargs="?", default=".",
                        help="Repository path (default: current)")
    parser.add_argument("--target", "-t",
                        help="Target branch (default: auto-detect)")
    parser.add_argument("--check", action="store_true",
                        help="Exit with code 1 if not ready")
    parser.add_argument("--json", action="store_true",
                        help="Output JSON format")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Show detailed suggestions")
    parser.add_argument("--skip", type=str, default="",
                        help="Rules to skip (comma-separated)")
    parser.add_argument("--version", action="version",
                        version=f"prcheck {__version__}")
    
    args = parser.parse_args()
    
    skip_rules = set(args.skip.split(",")) if args.skip else set()
    
    checker = PRChecker(args.path, args.target)
    result = checker.run_checks(skip_rules)
    
    if args.json:
        output_json(result)
    else:
        print_results(result, verbose=args.verbose)
    
    if args.check and not result.ready:
        sys.exit(1)


if __name__ == "__main__":
    main()
