# CHEATSHEET — windows-encoding-preflight-lint

## What it is / who it is for

A linter that statically scans `.ps1`, `.bat`, `.cmd`, `.py` and `.sh` files **before you ship them** for missing BOMs, non-ASCII bytes in batch files, box/block characters, mixed CRLF, missing PowerShell encoding setup, and missing Python `open()` encodings. Deterministic rule-table only — no LLM — and zero dependencies beyond the Python standard library.

**Who it is for:** developers shipping CLI kits, scripts and tools to users on legacy-codepage Windows — CP949 (Korea), 932 (Japan), 936 (China), 1252 (Western Europe). Even if you develop on macOS/Linux, you need this if your audience includes Windows users on those codepages.

---

## The 7 detection rules at a glance

| Rule ID | What it catches | Severity | Autofix (`--fix`) |
|---|---|---|---|
| `BOM-MISSING` | `.ps1` missing the UTF-8 BOM (first 3 bytes) | BLOCK | Yes — prepend 3-byte BOM |
| `CRLF-LF-MIXED` | Mixed CRLF/LF line endings, or CRLF in a `.sh` | WARN | Yes — normalize `\r\n` to `\n` |
| `PS-NO-CHCP` | `.ps1` missing `chcp 65001` or `[Console]::OutputEncoding` | WARN | Yes — insert `chcp 65001 \| Out-Null` at the entry point |
| `PS-NO-OUTPUTENCODING` | `.ps1` missing `$OutputEncoding` | WARN | Yes — insert `$OutputEncoding = [System.Text.Encoding]::UTF8` at the entry point |
| `CP949-NON-ASCII` | Bytes >= 0x80 in `.bat`/`.cmd` | BLOCK | Excluded — risks destroying source intent, human judgment required |
| `UNICODE-BLOCK-CHAR` | Box-drawing, block-element and emoji characters | WARN | Excluded — character meaning requires judgment |
| `PY-NO-ENCODING-DECL` | `.py` `open()` calls missing the `encoding=` argument | WARN | Excluded — human judgment required |

One or more BLOCK → exit code 1 (CI/hook blocks). WARN only → exit code 0 (not blocking).

---

## Autofixer: the 4 rules, key behavior

Only the 4 rules marked above are auto-fixable.

- **Dry-run is the default**: without an explicit `--fix`, files are never touched; only `[FIX-PREVIEW]` lines are printed.
- **Automatic backups**: `--fix` writes a `.bak` file next to each original before modifying it (skip with `--no-backup`).
- **Idempotent by design**: running `--fix` twice on a file that already has a BOM changes nothing the second time — no `[FIX]` output is the expected result.
- **Fixed fix order**: applied as `BOM-MISSING → CRLF-LF-MIXED → PS-NO-CHCP → PS-NO-OUTPUTENCODING`.
- **The 3 detect-only rules (`CP949-NON-ASCII`, `UNICODE-BLOCK-CHAR`, `PY-NO-ENCODING-DECL`) are never touched by `--fix`.** Their violations remaining in the post-fix rescan is normal.

---

## Frequently used commands

```bash
# Detect (dry-run - no files modified)
python enc_preflight.py ./dist

# Detect on a single file
python enc_preflight.py setup.ps1

# Run the autofixer for real (backups created automatically first)
python enc_preflight.py --fix ./dist

# Fix + diff output (before/after comparison)
python enc_preflight.py --fix --diff ./dist

# Fix without backups
python enc_preflight.py --fix --no-backup ./dist

# One-liner for CI (GitHub Actions etc.)
python enc_preflight.py .
```

---

## Exit code contract

| Exit code | Meaning | Violation state |
|---|---|---|
| `0` | Pass | No violations, or WARN only |
| `1` | Fail | One or more BLOCK violations |
| `2` | Argument error | Run without a path — never occurs under hook/CI operation |

**Caution:** any guidance claiming "exit code 2 = BLOCK" is wrong. 2 is an argument error; BLOCK is 1.

---

## Minimal pre-commit hook wiring

**pre-commit framework style (`.pre-commit-config.yaml`, repository root):**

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

Install:
```bash
pip install pre-commit
pre-commit install
```

**Plain git hook style:**

```bash
cp ci/pre-commit .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

---

## Minimal GitHub Actions wiring

**File location:** `.github/workflows/encoding-preflight.yml`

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

**Why `ubuntu-latest`:** on `windows-latest`, `actions/checkout` can convert LF files to CRLF at checkout, flooding you with false-positive `CRLF-LF-MIXED` WARNs.

---

## Common pitfalls

**I added the BOM but the linter still flags it**
Even after saving as "UTF-8 with BOM" in VS Code, git can strip the BOM at checkout if `.gitattributes` does not handle `*.ps1`. Consider adding `*.ps1 binary` or `*.ps1 text eol=crlf` to `.gitattributes`.

**I added `chcp 65001` but non-ASCII output is still garbled**
`chcp 65001` only switches the console I/O codepage. Strings leaving through the pipeline need `$OutputEncoding` set separately. If both `PS-NO-CHCP` and `PS-NO-OUTPUTENCODING` fire, add this bundle at the very top of the script.

```powershell
chcp 65001 > $null
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
```

**I edited a `.sh` file on Windows and shipped it**
Windows editors default to CRLF. bash reads the `\r` as a character glued to the command and fails with `bad interpreter`-style errors. Run `dos2unix install.sh`, or set your editor's line ending to LF and re-save.

**I ran it without `--fix` and no files changed**
The default behavior is a dry-run. To actually modify files you must pass `--fix` explicitly. This is by design.

---

## Success evidence

**No violations:**
```
[OK] No encoding violations.
```
Exit code 0.

**Successful rescan after `--fix`:**
```
=== Re-verification ===
[OK] Remaining violations for the 4 auto-fix rules: 0 (fix complete)
```

On GitHub Actions, success is the "Run encoding preflight" step showing a green check.
