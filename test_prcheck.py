#!/usr/bin/env python3
"""Tests for prcheck."""

import tempfile
import os
import sys
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from prcheck import PRChecker, CRITICAL, HIGH, MEDIUM, LOW, INFO


class TestPRChecker:
    """Test the PRChecker class."""
    
    def create_repo(self, commits: list = None, branch: str = "feature/test") -> Path:
        """Create a temporary git repo with commits."""
        tmpdir = tempfile.mkdtemp()
        
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@test.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@test.com"
        }
        
        # Init repo
        subprocess.run(["git", "init"], cwd=tmpdir, capture_output=True, env=env)
        subprocess.run(["git", "checkout", "-b", "main"], cwd=tmpdir, capture_output=True, env=env)
        
        # Initial commit on main
        (Path(tmpdir) / "README.md").write_text("# Test")
        subprocess.run(["git", "add", "."], cwd=tmpdir, capture_output=True, env=env)
        subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=tmpdir, capture_output=True, env=env)
        
        # Create feature branch
        subprocess.run(["git", "checkout", "-b", branch], cwd=tmpdir, capture_output=True, env=env)
        
        # Add commits
        for i, commit in enumerate(commits or [{"file": "test.py", "content": "# test", "message": "Add test"}]):
            file_name = commit.get("file", f"file{i}.py")
            content = commit.get("content", f"# file {i}")
            message = commit.get("message", f"Commit {i}")
            
            (Path(tmpdir) / file_name).write_text(content)
            subprocess.run(["git", "add", "."], cwd=tmpdir, capture_output=True, env=env)
            subprocess.run(["git", "commit", "-m", message], cwd=tmpdir, capture_output=True, env=env)
        
        return Path(tmpdir)
    
    def cleanup(self, path: Path):
        """Clean up temporary directory."""
        import shutil
        shutil.rmtree(path, ignore_errors=True)
    
    # PR01 - WIP commits
    def test_pr01_no_wip(self):
        repo = self.create_repo([
            {"message": "Add new feature"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(2, 15)})
            pr01 = [c for c in result.checks if c.rule == "PR01"]
            assert len(pr01) == 1
            assert pr01[0].passed
        finally:
            self.cleanup(repo)
    
    def test_pr01_has_wip(self):
        repo = self.create_repo([
            {"message": "WIP: work in progress"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(2, 15)})
            pr01 = [c for c in result.checks if c.rule == "PR01"]
            assert len(pr01) == 1
            assert not pr01[0].passed
        finally:
            self.cleanup(repo)
    
    def test_pr01_has_fixup(self):
        repo = self.create_repo([
            {"message": "fixup! previous commit"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(2, 15)})
            pr01 = [c for c in result.checks if c.rule == "PR01"]
            assert len(pr01) == 1
            assert not pr01[0].passed
        finally:
            self.cleanup(repo)
    
    # PR04 - Merge conflicts
    def test_pr04_no_conflicts(self):
        repo = self.create_repo([{"message": "Clean commit"}])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 4})
            pr04 = [c for c in result.checks if c.rule == "PR04"]
            assert len(pr04) == 1
            assert pr04[0].passed
        finally:
            self.cleanup(repo)
    
    # PR06 - TODO in diff
    def test_pr06_no_todo(self):
        repo = self.create_repo([
            {"file": "clean.py", "content": "# Clean code\ndef foo(): pass", "message": "Add clean code"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 6})
            pr06 = [c for c in result.checks if c.rule == "PR06"]
            assert len(pr06) == 1
            assert pr06[0].passed
        finally:
            self.cleanup(repo)
    
    def test_pr06_has_todo(self):
        repo = self.create_repo([
            {"file": "todo.py", "content": "# TODO: fix this\ndef foo(): pass", "message": "Add todo"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 6})
            pr06 = [c for c in result.checks if c.rule == "PR06"]
            assert len(pr06) == 1
            assert not pr06[0].passed
        finally:
            self.cleanup(repo)
    
    # PR07 - Debug code
    def test_pr07_no_debug(self):
        repo = self.create_repo([
            {"file": "clean.py", "content": "def foo():\n    return 42", "message": "Add clean code"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 7})
            pr07 = [c for c in result.checks if c.rule == "PR07"]
            assert len(pr07) == 1
            assert pr07[0].passed
        finally:
            self.cleanup(repo)
    
    def test_pr07_has_breakpoint(self):
        repo = self.create_repo([
            {"file": "debug.py", "content": "def foo():\n    breakpoint()\n    return 42", "message": "Add debug"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 7})
            pr07 = [c for c in result.checks if c.rule == "PR07"]
            assert len(pr07) == 1
            assert not pr07[0].passed
        finally:
            self.cleanup(repo)
    
    # PR10 - Secrets
    def test_pr10_no_secrets(self):
        repo = self.create_repo([
            {"file": "config.py", "content": "API_KEY = os.environ['KEY']", "message": "Add config"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 10})
            pr10 = [c for c in result.checks if c.rule == "PR10"]
            assert len(pr10) == 1
            assert pr10[0].passed
        finally:
            self.cleanup(repo)
    
    def test_pr10_has_aws_key(self):
        repo = self.create_repo([
            {"file": "secrets.py", "content": "AWS_KEY = 'AKIAIOSFODNN7EXAMPLE'", "message": "Add secrets"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 10})
            pr10 = [c for c in result.checks if c.rule == "PR10"]
            assert len(pr10) == 1
            assert not pr10[0].passed
        finally:
            self.cleanup(repo)
    
    # PR11 - Meaningful commits
    def test_pr11_meaningful(self):
        repo = self.create_repo([
            {"message": "Add user authentication module"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 11})
            pr11 = [c for c in result.checks if c.rule == "PR11"]
            assert len(pr11) == 1
            assert pr11[0].passed
        finally:
            self.cleanup(repo)
    
    def test_pr11_trivial(self):
        repo = self.create_repo([
            {"message": "fix"}
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 11})
            pr11 = [c for c in result.checks if c.rule == "PR11"]
            assert len(pr11) == 1
            assert not pr11[0].passed
        finally:
            self.cleanup(repo)
    
    # PR12 - Branch naming
    def test_pr12_feature_branch(self):
        repo = self.create_repo(branch="feature/add-login")
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 12})
            pr12 = [c for c in result.checks if c.rule == "PR12"]
            assert len(pr12) == 1
            assert pr12[0].passed
        finally:
            self.cleanup(repo)
    
    def test_pr12_main_branch(self):
        tmpdir = tempfile.mkdtemp()
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@test.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@test.com"
        }
        subprocess.run(["git", "init"], cwd=tmpdir, capture_output=True, env=env)
        subprocess.run(["git", "checkout", "-b", "main"], cwd=tmpdir, capture_output=True, env=env)
        (Path(tmpdir) / "README.md").write_text("# Test")
        subprocess.run(["git", "add", "."], cwd=tmpdir, capture_output=True, env=env)
        subprocess.run(["git", "commit", "-m", "Initial"], cwd=tmpdir, capture_output=True, env=env)
        
        try:
            checker = PRChecker(tmpdir, "main")
            result = checker.run_checks(skip_rules={f"PR{i:02d}" for i in range(1, 15) if i != 12})
            pr12 = [c for c in result.checks if c.rule == "PR12"]
            assert len(pr12) == 1
            assert not pr12[0].passed
        finally:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)
    
    # Stats
    def test_stats_commits(self):
        repo = self.create_repo([
            {"message": "Commit 1"},
            {"file": "file2.py", "message": "Commit 2"},
            {"file": "file3.py", "message": "Commit 3"},
        ])
        try:
            checker = PRChecker(repo, "main")
            result = checker.run_checks()
            assert result.stats["commits"] == 3
        finally:
            self.cleanup(repo)


class TestReadyPR:
    """Test that a well-formed PR passes all checks."""
    
    def test_ready_pr(self):
        tmpdir = tempfile.mkdtemp()
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@test.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@test.com"
        }
        
        # Create repo
        subprocess.run(["git", "init"], cwd=tmpdir, capture_output=True, env=env)
        subprocess.run(["git", "checkout", "-b", "main"], cwd=tmpdir, capture_output=True, env=env)
        
        (Path(tmpdir) / "README.md").write_text("# Test Project")
        subprocess.run(["git", "add", "."], cwd=tmpdir, capture_output=True, env=env)
        subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=tmpdir, capture_output=True, env=env)
        
        # Create feature branch
        subprocess.run(["git", "checkout", "-b", "feature/add-auth"], cwd=tmpdir, capture_output=True, env=env)
        
        # Add clean code with tests
        (Path(tmpdir) / "auth.py").write_text("def login(user, password):\n    return True")
        (Path(tmpdir) / "test_auth.py").write_text("def test_login():\n    assert login('u', 'p')")
        subprocess.run(["git", "add", "."], cwd=tmpdir, capture_output=True, env=env)
        subprocess.run(["git", "commit", "-m", "feat: Add authentication module"], cwd=tmpdir, capture_output=True, env=env)
        
        try:
            checker = PRChecker(tmpdir, "main")
            result = checker.run_checks()
            
            # Should be ready
            assert result.ready
            
            # No critical/high failures
            failures = [c for c in result.checks if not c.passed and c.severity in (CRITICAL, HIGH)]
            assert len(failures) == 0
        finally:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)


def run_tests():
    """Run all tests and report results."""
    import traceback
    
    test_classes = [TestPRChecker, TestReadyPR]
    
    total_tests = 0
    passed_tests = 0
    failed_tests = []
    
    for test_class in test_classes:
        instance = test_class()
        test_methods = [m for m in dir(instance) if m.startswith('test_')]
        
        for method_name in test_methods:
            total_tests += 1
            method = getattr(instance, method_name)
            
            try:
                method()
                passed_tests += 1
                print(f"  ✓ {test_class.__name__}.{method_name}")
            except AssertionError as e:
                failed_tests.append((f"{test_class.__name__}.{method_name}", str(e)))
                print(f"  ✗ {test_class.__name__}.{method_name}: {e}")
            except Exception as e:
                failed_tests.append((f"{test_class.__name__}.{method_name}", traceback.format_exc()))
                print(f"  ✗ {test_class.__name__}.{method_name}: {e}")
    
    print(f"\n{'='*60}")
    print(f"Results: {passed_tests}/{total_tests} tests passed")
    
    if failed_tests:
        print(f"\nFailed tests:")
        for name, error in failed_tests:
            print(f"  - {name}")
    
    return len(failed_tests) == 0


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
