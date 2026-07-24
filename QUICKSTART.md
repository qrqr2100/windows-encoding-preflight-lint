# QUICKSTART — first-run onboarding

This card walks you through the **one-time** manual first run in your own repository: install → scan → read the violations → autofixer dry-run → apply → confirm clean. CI/hook automation (pre-commit, GitHub Actions) is out of scope here — see [CI-INTEGRATION.md](./CI-INTEGRATION.md).

## What this is

`enc_preflight.py` is a static linter that catches encoding crash points in `.ps1`, `.bat`, `.cmd`, `.py` and `.sh` files before you ship them. It runs off a deterministic rule table — no LLM — and installs nothing beyond the standard library. `--fix` is built into the same file, so autofixing runs from this one file too.

## Why you need it

On the developer's machine (macOS, English Windows, PowerShell 7) UTF-8 is the default, so encoding problems stay invisible. Ship to Windows PowerShell 5.1 on a legacy codepage (CP949 Korean, 932 Japanese, 936 Chinese) and a BOM-less `.ps1` can be misinterpreted and crash. A `.sh` with CRLF can fail in bash with `bad interpreter`, and Python `open()`'s default can raise `UnicodeDecodeError` on a CP949 machine. These failures are usually discovered through user bug reports. This linter catches those crashes before deployment.

## Prerequisites

- Python 3.7+ (uses `@dataclass`). No external packages.
- The single file `enc_preflight.py` at your repository root, or wherever you run the scan from.

---

## Step 1. Confirm the file is in place

```
python enc_preflight.py
```

Running without a path argument prints the usage message and returns **exit code 2** (argument error). That is your proof that "the file exists and Python read it".

If it fails: check that `python` is Python 3. On some systems, use `python3` instead.

---

## Step 2. Scan your repository (detection only, no files modified)

```
python enc_preflight.py ./dist
```

Replace `./dist` with the directory or single file to scan. Use `.` to scan the whole repository.

Success evidence when there are no violations:
```
[OK] No encoding violations.
```
Exit code 0. Safe to ship.

Example output when violations exist:
```
=== enc_preflight results: 1 BLOCK / 2 WARN ===

[BLOCK] BOM-MISSING  dist/install.ps1
       install.ps1: UTF-8 BOM missing. PowerShell 5.1 may misinterpret this file as CP949 and crash. Prepend 0xEF 0xBB 0xBF (UTF-8 BOM) as the first 3 bytes of the file.

[WARN] CRLF-LF-MIXED  dist/deploy.sh
       deploy.sh: CRLF line endings in a .sh file. May trigger 'bad interpreter' errors in bash.

Total: BLOCK 1 / WARN 2
BLOCK violations present. Fix before shipping.
```
Exit code 1 = one or more BLOCK violations. Fix before you ship.

**Exit code meanings:**

| Code | Meaning |
|---|---|
| `0` | Pass (no violations, or WARN only) |
| `1` | One or more BLOCK violations — deployment blocked |
| `2` | Argument error (run without a path) |

How to read a violation: note the rule ID after `[BLOCK]` (e.g. `BOM-MISSING`). Detailed fix procedures per rule are in [FIX-GUIDE.md](./FIX-GUIDE.md).

---

## Step 3. Preview what the autofixer would change (dry-run, no files modified)

The autofixer repairs the 4 auto-fixable rules (BOM-MISSING, CRLF-LF-MIXED, PS-NO-CHCP, PS-NO-OUTPUTENCODING). Without `--fix` it never touches a file — that is the default (dry-run).

```
python enc_preflight.py ./dist
```

If the dry-run finds pending fixes, `[FIX-PREVIEW]` lines appear like this:
```
[enc_preflight] dry-run (detection only). No files will be modified.
To actually fix: python enc_preflight.py --fix <path>

[FIX-PREVIEW] dist/install.ps1 - BOM-MISSING: prepend 3-byte UTF-8 BOM
[FIX-PREVIEW] dist/deploy.sh - CRLF-LF-MIXED: normalize \r\n -> \n (42 lines)

Pending fixes: 2. To apply: python enc_preflight.py --fix <path>
```

Seeing `[FIX-PREVIEW]` lines for the files you expected means success.

**Rules the autofixer does not touch** (detect-only — source intent requires human judgment):
- `CP949-NON-ASCII`: see [FIX-GUIDE.md](./FIX-GUIDE.md) rule 2
- `UNICODE-BLOCK-CHAR`: rule 3
- `PY-NO-ENCODING-DECL`: rule 7

---

## Step 4. Apply the autofixer (files change, backups created automatically)

```
python enc_preflight.py --fix ./dist
```

With `--fix`, files are actually modified. The original of each modified file is backed up automatically as a `.bak` file first.

What success looks like:
```
[enc_preflight --fix] Modifying files. Backups=on
[BACKUP] dist/install.ps1 -> dist/install.ps1.bak
[FIX] dist/install.ps1 - BOM-MISSING: prepend 3-byte UTF-8 BOM
[BACKUP] dist/deploy.sh -> dist/deploy.sh.bak
[FIX] dist/deploy.sh - CRLF-LF-MIXED: normalize \r\n -> \n (42 lines)

=== Re-verification ===
[OK] Remaining violations for the 4 auto-fix rules: 0 (fix complete)
[INFO] Detect-only violations remain: 1 (not auto-fixable - check manually)
```

`[OK] Remaining violations for the 4 auto-fix rules: 0` means success. You can delete the `.bak` files once you have reviewed the changes.

To fix without backups:
```
python enc_preflight.py --fix --no-backup ./dist
```

---

## Step 5. Final scan to confirm the tree is clean

```
python enc_preflight.py ./dist
```

Once the 4 auto-fix rules are resolved, they no longer appear. Detect-only violations (CP949-NON-ASCII, UNICODE-BLOCK-CHAR, PY-NO-ENCODING-DECL) that remain are printed as `[WARN]` or `[BLOCK]`. WARN does not block the release; if `CP949-NON-ASCII` (BLOCK) remains, resolve it manually using [FIX-GUIDE.md](./FIX-GUIDE.md).

---

## Stuck? Where to go next

- Detailed fix procedure for each violation: [FIX-GUIDE.md](./FIX-GUIDE.md)
- Wiring CI/pre-commit hooks (automatic run on every release): [CI-INTEGRATION.md](./CI-INTEGRATION.md)
- Rule severities and the exit code contract in detail: [RULES.md](./RULES.md)
