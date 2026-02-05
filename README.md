# prcheck

**Pull Request Readiness Checker** — verify your branch before opening a PR. Zero dependencies.

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-green.svg)]()

## Why?

PRs get rejected for avoidable reasons:

- **WIP commits** → "Oops, forgot to squash"
- **Debug code** → `breakpoint()` in the diff
- **Secrets leaked** → API key in config
- **Trivial messages** → "fix", "update", "stuff"
- **Branch behind** → Merge conflicts incoming

Run `prcheck` before opening. Fix issues before reviewers see them.

## Installation

```bash
# Copy the single file
curl -O https://raw.githubusercontent.com/kriskimmerle/prcheck/main/prcheck.py
chmod +x prcheck.py

# Or clone
git clone https://github.com/kriskimmerle/prcheck.git
```

## Usage

```bash
# Check current branch
python prcheck.py

# Check against specific target
python prcheck.py --target develop

# CI mode (exit 1 if not ready)
python prcheck.py --check

# JSON output
python prcheck.py --json

# Skip specific checks
python prcheck.py --skip PR06,PR13
```

## Checks

| Check | Severity | Description |
|-------|----------|-------------|
| PR01 | HIGH | No WIP/fixup/squash commits |
| PR02 | LOW | Commit message quality |
| PR03 | MEDIUM | Branch is up to date with target |
| PR04 | CRITICAL | No merge conflicts |
| PR05 | MEDIUM | Changes have corresponding tests |
| PR06 | LOW | No TODO/FIXME introduced |
| PR07 | HIGH | No debug code (breakpoint, pdb) |
| PR08 | MEDIUM | Reasonable number of files changed |
| PR09 | MEDIUM | No large files added |
| PR10 | CRITICAL | No secrets in diff |
| PR11 | LOW | Meaningful commit messages |
| PR12 | INFO | Branch naming conventions |
| PR13 | LOW | No console.log/print statements |
| PR14 | MEDIUM | Reviewable diff size |

## Output

```
🔍 PR Check: feature/add-auth → main
   Commits: 3 | Files: 5
   Changes: +142 / -23
==================================================
✅ [PR01] No WIP commits
   🟠 No WIP or fixup commits found
❌ [PR07] No debug code
   🟠 Debug code found: breakpoint()
   💡 Remove debug statements before merging
✅ [PR10] No secrets
   🔴 No secrets detected in changes
❌ [PR11] Meaningful commits
   🔵 1 trivial commit message(s)
   💡 Examples: fix
==================================================
📊 12/14 checks passed

⚠️  Not ready - fix issues above first
```

## Secret Detection

prcheck detects common secret patterns:
- AWS Access Keys (`AKIA...`)
- GitHub PATs (`ghp_...`)
- OpenAI Keys (`sk-...`)
- Anthropic Keys (`sk-ant-...`)
- Private Keys (`-----BEGIN PRIVATE KEY-----`)
- Hardcoded passwords

## CI Integration

### GitHub Actions

```yaml
name: PR Check
on: pull_request

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: PR Check
        run: |
          curl -sO https://raw.githubusercontent.com/kriskimmerle/prcheck/main/prcheck.py
          python prcheck.py --check --target ${{ github.base_ref }}
```

### Pre-push Hook

```bash
# .git/hooks/pre-push
#!/bin/sh
python prcheck.py --check || exit 1
```

## JSON Output

```json
{
  "branch": "feature/add-auth",
  "target": "main",
  "ready": false,
  "stats": {
    "commits": 3,
    "files_changed": 5,
    "insertions": 142,
    "deletions": 23
  },
  "checks": [
    {
      "rule": "PR07",
      "name": "No debug code",
      "passed": false,
      "message": "Debug code found: breakpoint()",
      "severity": "high"
    }
  ]
}
```

## Common Workflow

```bash
# On your feature branch
git add .
git commit -m "feat: Add user authentication"

# Before opening PR
python prcheck.py

# If issues found, fix them
git commit --amend  # or interactive rebase

# When ready
gh pr create  # or open PR in browser
```

## Why Zero Dependencies?

1. **No supply chain risk** — Single file you can audit
2. **Just copy and run** — Works in any environment
3. **Fast** — Pure git commands and regex

## License

MIT
