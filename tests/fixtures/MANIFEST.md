# Goldset fixture manifest — tests/fixtures/

This directory is the goldset regression corpus for `enc_preflight.py`. Each rule has a pair of files — one with the violation (known-bad) and one without (known-good) — plus separate before/after pairs for the autofixer (`--fix`).

- `tests/fixtures/<rule>/` — detection fixtures (F01–F16)
- `tests/fixtures/fix/<rule>/` — autofixer before/after fixtures (FX01–FX05)

**The fixture files are materialized as real bytes.** BOM files start with the 3 bytes `EF BB BF`, CP949 files contain actual CP949-encoded bytes, and CRLF files contain actual `0D 0A` bytes. Several fixtures deliberately contain Korean (Hangul) text — that is intentional test data exercising the CJK/legacy-codepage crash paths, and it must never be "cleaned up" or re-encoded.

> **Expected-verdict notation:** the "expected" column refers to each fixture's **target rule**. The linter applies every applicable rule to a file, so a fixture can also fire rules other than its target (e.g. a `.ps1` containing Korean without chcp fires both PS-NO-CHCP and PS-NO-OUTPUTENCODING). The "co-firing" column lists those side violations.

---

## 1. Detection fixtures (F01–F16)

| Fixture | File | Target rule | Expected (target rule) | Co-firing |
|---|---|---|---|---|
| F01 | `bom-missing/bad_no_bom.ps1` | BOM-MISSING | BLOCK | PS-NO-CHCP / PS-NO-OUTPUTENCODING WARN (Korean text + no chcp) |
| F02 | `bom-missing/good_with_bom.ps1` | BOM-MISSING | no violation | PS-NO-CHCP / PS-NO-OUTPUTENCODING WARN (Korean text + no chcp) |
| F03 | `cp949-non-ascii/bad_cp949_echo.bat` | CP949-NON-ASCII | BLOCK (`:2`, byte 0xBE) | none |
| F04 | `cp949-non-ascii/good_ascii_only.bat` | CP949-NON-ASCII | no violation | none |
| F05 | `unicode-block-char/bad_box_chars.ps1` | UNICODE-BLOCK-CHAR | WARN (`:4`, `:6` — U+2500 `─`) | none (BOM, chcp and $OutputEncoding all present) |
| F06 | `unicode-block-char/good_ascii_progress.ps1` | UNICODE-BLOCK-CHAR | no violation | none |
| F07 | `ps-no-chcp/bad_korean_no_chcp.ps1` | PS-NO-CHCP | WARN | PS-NO-OUTPUTENCODING WARN ($OutputEncoding missing too) |
| F08 | `ps-no-chcp/good_korean_with_chcp.ps1` | PS-NO-CHCP | no violation | PS-NO-OUTPUTENCODING WARN (chcp only, no $OutputEncoding) |
| F09 | `ps-no-outputencoding/bad_korean_no_outenc.ps1` | PS-NO-OUTPUTENCODING | WARN | none (chcp present, so PS-NO-CHCP suppressed) |
| F10 | `ps-no-outputencoding/good_korean_with_outenc.ps1` | PS-NO-OUTPUTENCODING | no violation | none |
| F11 | `crlf-lf-mixed/bad_mixed_sh.sh` | CRLF-LF-MIXED | WARN (mixed branch) | none |
| F12 | `crlf-lf-mixed/bad_crlf_only_sh.sh` | CRLF-LF-MIXED | WARN (.sh CRLF-only branch) | none |
| F13 | `crlf-lf-mixed/good_lf_only.sh` | CRLF-LF-MIXED | no violation | none |
| F14 | `py-no-encoding-decl/bad_open_no_enc.py` | PY-NO-ENCODING-DECL | WARN x2 (`:5`, `:11`) | none |
| F15 | `py-no-encoding-decl/good_open_with_enc.py` | PY-NO-ENCODING-DECL | no violation | none |
| F16 | `py-no-encoding-decl/good_fdopen_no_fp.py` | PY-NO-ENCODING-DECL | no violation (false-positive guard: `os.fdopen` / `obj.open` not flagged) | none |

**Full detection scan summary** (`python enc_preflight.py tests/fixtures/`): 2 BLOCK (F01, F03) + many WARN, exit code 1.

**Note — what "good" fixtures mean:** `good_with_bom.ps1` (F02) and `good_korean_with_chcp.ps1` (F08) are violation-free **with respect to their target rule only**. Their purpose is to verify the target rule stays suppressed; other PS rules may co-fire because of Korean text plus missing settings. The files clean across all rules are F04, F06, F10, F13, F15 and F16.

---

## 2. Autofixer before/after fixtures (FX01–FX05)

Located under `tests/fixtures/fix/`; each pair captures a rule's state before and after autofixing. **Each before-file is isolated so only its target rule fires, and each after-file is the byte-for-byte result of actually running `enc_preflight.py --fix` on the before-file** — i.e. `--fix(before) == after` holds at the byte level, making these true regression oracles.

| Fixture | before → after | Target rule | Transformation |
|---|---|---|---|
| FX01 | `fix/bom-missing/before_no_bom.ps1` → `after_with_bom.ps1` | BOM-MISSING | `EF BB BF` inserted as the first 3 bytes (after = before + 3B) |
| FX02 | `fix/crlf-lf-mixed/before_crlf_mixed.sh` → `after_lf_only.sh` | CRLF-LF-MIXED | every `\r\n` → `\n` (2 lines, after = before − 2B) |
| FX03 | `fix/ps-no-chcp/before_no_chcp.ps1` → `after_with_chcp.ps1` | PS-NO-CHCP | `chcp 65001 \| Out-Null` inserted before line 1 |
| FX03-C | `fix/ps-no-chcp/before_requires_no_chcp.ps1` → `after_requires_with_chcp.ps1` | PS-NO-CHCP | chcp inserted after the `#Requires` first line (as line 2) |
| FX04 | `fix/ps-no-outputencoding/before_no_outenc.ps1` → `after_with_outenc.ps1` | PS-NO-OUTPUTENCODING | `$OutputEncoding = [System.Text.Encoding]::UTF8` inserted after the chcp line (as line 2) |
| FX05 | `fix/ps-both-rules/before_no_chcp_no_outenc.ps1` → `after_chcp_and_outenc.ps1` | PS-NO-CHCP + PS-NO-OUTPUTENCODING | chcp and $OutputEncoding inserted in sequence (chained-application check) |

### Autofixer behavior consistency notes (measured)

The linter's `--fix` applies the 4 auto-fix rules that fire on a file in fixed order (`BOM-MISSING → CRLF-LF-MIXED → PS-NO-CHCP → PS-NO-OUTPUTENCODING`). Each fix fixture is **isolated so only its target rule fires**, keeping the ordering out of the picture:

- `before_no_bom.ps1` is ASCII-only, so only BOM-MISSING fires → `after_with_bom.ps1` = just the 3 BOM bytes prepended (before + 3B).
- `before_no_chcp.ps1` already has the BOM and `$OutputEncoding`, so only PS-NO-CHCP fires → `after_with_chcp.ps1` = just the one chcp line inserted.
- `before_no_outenc.ps1` already has the BOM and chcp, so only PS-NO-OUTPUTENCODING fires → `after_with_outenc.ps1` = just the one `$OutputEncoding` line inserted.
- The two-rule chain is covered by `ps-both-rules/` (neither chcp nor `$OutputEncoding` present → sequential insertion).

Each after-file matches the result of actually applying `--fix` to its before-file **byte for byte** (measured with the assembled `enc_preflight.py` — all 6 pairs).

**Idempotency (measured):** running `--fix` twice in a row on a copy of `fix/` produces no `[FIX]` output on the second run and no byte changes. The re-verification output stays `[OK] Remaining violations for the 4 auto-fix rules: 0`.

---

## 3. Regression commands

```bash
# Full detection scan (expect 2 BLOCK + many WARN, exit code 1)
python enc_preflight.py tests/fixtures/

# Per-rule known-bad scans (confirm the rule fires)
python enc_preflight.py tests/fixtures/bom-missing/bad_no_bom.ps1
python enc_preflight.py tests/fixtures/cp949-non-ascii/bad_cp949_echo.bat
python enc_preflight.py tests/fixtures/py-no-encoding-decl/bad_open_no_enc.py

# Autofixer before -> after verification (run on a copy - preserve the original fixtures)
cp -r tests/fixtures/fix /tmp/fixcopy
python enc_preflight.py --fix /tmp/fixcopy        # 1st run: [FIX] output
python enc_preflight.py --fix /tmp/fixcopy        # 2nd run: no [FIX] (idempotent)
```

## 4. How the fixtures were generated (for reproduction)

The fixtures were generated with Python for exact byte control. Representative examples:

- **BOM file**: `b'\xef\xbb\xbf' + body.encode('utf-8')`, or `open(..., encoding='utf-8-sig')`
- **BOM-less UTF-8**: `open(..., encoding='utf-8')` (first byte is ASCII, e.g. `0x23` `#`)
- **CP949 `.bat`**: `"@echo off\necho 안녕하세요\npause\n".encode('cp949')` (Korean text encoded as CP949 bytes)
- **Mixed CRLF/LF `.sh`**: `open(..., 'wb').write(b'#!/bin/bash\r\necho "start"\necho "step 2"\r\necho "done"\n')`
- **Box characters**: body contains `─` (U+2500, UTF-8 `E2 94 80`); BOM + chcp + $OutputEncoding included to isolate the other rules
