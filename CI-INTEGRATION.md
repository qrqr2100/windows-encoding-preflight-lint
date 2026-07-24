# Pre-deployment automation guide (pre-commit hook + GitHub Actions)

How to wire the kit's core value — "preflight", an automatic gate before deployment — into your actual release flow. Bundled files: `ci/pre-commit` (plain git hook), `.pre-commit-config.yaml` (pre-commit framework), `.github/workflows/encoding-preflight.yml` (GitHub Actions).

## 0. What this is and why it matters

A "preflight" is the instrument check an aircraft runs before takeoff. Running `enc_preflight.py` **manually once** is "checking by hand before departure"; **plugging it into** a pre-commit hook and GitHub Actions is "wiring an automatic pre-takeoff check into the machine".

A manual one-off run only works while the developer remembers it; under pressure, it gets skipped. Hook/CI integration instead **ties the check to the act of committing or opening a PR**, so the check runs even when the developer forgets, when a first-time contributor pushes, or during a frantic pre-release fix. Building a linter and not integrating it is like buying an inspection device and leaving it in the warehouse.

## A. Local pre-commit hook

Runs the check on your machine right before each commit. Two flavors.

### a1. Plain git hook (`ci/pre-commit`)

Works without installing the pre-commit framework. With `enc_preflight.py` at the repository root, copy the bundled `ci/pre-commit` script to `.git/hooks/pre-commit` and make it executable.

```sh
cp ci/pre-commit .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

**Notes:**
- git does not track `.git/hooks/`. To share with a team, keep the hook's original in a **tracked path** like `ci/pre-commit` (this kit ships it that way) and document the activation commands above in your README (git hooks do not deploy themselves).
- If `enc_preflight.py` lives somewhere other than the root, adjust the `LINTER` variable in the script.

The script runs the linter only on staged files with target extensions, and blocks the commit if any run returns exit code 1 (BLOCK). WARN-only output lets the commit through.

### a2. `pre-commit` framework (`.pre-commit-config.yaml`)

For environments using the `pre-commit` framework. Better for team sharing and version pinning.

**Prerequisites:**
```sh
pip install pre-commit
pre-commit install   # installs into .git/hooks/pre-commit automatically
```

Place the bundled `.pre-commit-config.yaml` at the repository root.

```yaml
repos:
  - repo: local
    hooks:
      - id: windows-encoding-preflight
        name: Windows Encoding Preflight Lint
        entry: python enc_preflight.py
        language: system
        files: '\.(ps1|bat|cmd|py|sh)$'
        pass_filenames: true
```

**`language: system` vs `language: python`**
- `system`: uses the `python` on the system PATH as-is, no virtualenv. This linter is stdlib-only, so this is sufficient.
- `python`: pre-commit builds an isolated virtualenv. Use it when there are external package dependencies (not needed here).

## B. GitHub Actions workflow

Runs automatically in CI on push/PR. Use the bundled `.github/workflows/encoding-preflight.yml` as-is.

```yaml
name: Windows Encoding Preflight
on:
  push:
    branches: [main]
  pull_request:
    branches: [main]
jobs:
  encoding-preflight:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Run encoding preflight
        run: python enc_preflight.py .
```

GitHub Actions automatically fails a `run` step that returns a non-zero exit code (no extra code needed).

**Strict mode (fail on WARN too):**
The linter returns exit code 0 when only WARNs are present. To turn WARNs into CI failures, wrap the `run` step like this:

```yaml
      - name: Encoding preflight (strict mode - WARN also fails)
        run: |
          set +e
          OUTPUT=$(python enc_preflight.py .)
          EXIT_CODE=$?
          echo "$OUTPUT"
          if echo "$OUTPUT" | grep -q '\[WARN\]'; then
            echo "WARN violations present; failing in strict mode." >&2
            exit 1
          fi
          exit $EXIT_CODE
```

## C. Exit code contract table

| Exit code | Meaning | Violation state |
|---|---|---|
| `0` | Pass | No violations **or WARN only** |
| `1` | Fail | One or more BLOCK violations |
| `2` | Argument error | Run without a path - never occurs under hook/CI operation |

**Important:** hooks/CI block on **exit code 1 (BLOCK)**. Any guidance saying "exit code 2 = BLOCK" is wrong (2 is an argument error).

**Failure criteria by mode:**

| Integration point | Lenient mode (recommended default) | Strict mode |
|---|---|---|
| git hook (a1/a2) | Only exit code `1` (BLOCK) blocks the commit | grep the output for `[WARN]`, then `exit 1` |
| GitHub Actions (B) | Only exit code `1` (BLOCK) fails CI | Use the strict-mode wrapper from section B |

Start with lenient mode. Blocking on every WARN in a codebase with many existing violations blocks every commit and breeds team pushback. Blocking on BLOCK first while treating WARN as advisory, then cleaning up gradually, is the practical path.

## D. Verifying success after wiring

### pre-commit hook

1. Deliberately create a test file without a BOM.
```sh
python3 -c "
with open('test_no_bom.ps1', 'w', encoding='utf-8') as f:
    f.write('# test\nWrite-Host \"hello\"\n')
"
```
2. Stage it and try to commit.
```sh
git add test_no_bom.ps1
git commit -m "test: hook test with a BOM-less file"
```
3. Success = **the commit is blocked**, with `[BLOCK] BOM-MISSING`-style output plus the `[enc_preflight] Commit blocked...` message.
4. Add the BOM (re-save with `encoding='utf-8-sig'`), `git add`, commit again, and confirm it **passes**.

### GitHub Actions

1. Push a branch containing a BOM-less `.ps1`, or open a PR.
2. Confirm the `Windows Encoding Preflight` workflow ran under the repository's Actions tab.
3. Success = the "Run encoding preflight" step shows a **red X (failure)** with `[BLOCK] BOM-MISSING` in the log.
4. Add the BOM, push, and confirm the step turns into a **green check (pass)**.

## E. Common pitfalls

**1 — The hook is installed but nothing happens on commit.** Missing execute permission, or a wrong `enc_preflight.py` path. Check permissions with `ls -la .git/hooks/pre-commit` (expect `-rwxr-xr-x`), and run `python3 enc_preflight.py .` directly first to confirm the script is found.

**2 — CRLF false positives flood a Windows runner.** With `runs-on: windows-latest`, `actions/checkout` defaults to `autocrlf=true` and converts LF files to CRLF at checkout, so files that were LF can raise `CRLF-LF-MIXED` / `.sh` CRLF WARNs. Switch to `ubuntu-latest`, or control line endings with a `.gitattributes` at the repository root.

```
# .gitattributes (prevent CRLF contamination)
* text=auto
*.sh  text eol=lf
*.py  text eol=lf
*.bat text eol=crlf
*.cmd text eol=crlf
*.ps1 binary        # binary recommended to preserve the BOM (text handling lets git touch it)
```

**3 — The `pre-commit` framework cannot find `enc_preflight.py`.** `language: system` uses the current PATH as-is and assumes `enc_preflight.py` is at the root with `entry` executing from the root. Run `pre-commit run --all-files` manually to debug path issues first.

**4 — A commit is blocked even though I only have WARNs.** In the default (lenient) mode WARN is printed but never blocks (section C: no BLOCK means exit code 0). If your commit was blocked, check whether a BLOCK violation is also present (assuming you did not add the strict-mode wrapper).
