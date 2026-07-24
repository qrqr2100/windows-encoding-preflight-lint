# Rule spec — windows-encoding-preflight-lint

Specification of the 7 rules checked by `enc_preflight.py`. Each rule has target extensions, a severity, an autofix flag, a rationale, and the real-world symptom it prevents.

- **Severity BLOCK**: returns exit code 1, so CI/pre-commit hooks block.
- **Severity WARN**: reported only, never blocking (no effect on the exit code).

## The 7 detection rules

| Rule ID | Name | Targets | Severity | Autofix (`--fix`) | Rationale | Real-world symptom |
|---|---|---|---|---|---|---|
| `BOM-MISSING` | Missing UTF-8 BOM | `.ps1` | BLOCK | Yes — prepend 3-byte BOM | PowerShell 5.1 can misinterpret a BOM-less `.ps1` using the legacy ANSI codepage (CP949 on Korean Windows, 932 on Japanese, 936 on Chinese) | A `.ps1` containing non-ASCII comments or strings can crash with parse errors or mojibake at run time |
| `CP949-NON-ASCII` | Non-ASCII bytes in batch files | `.bat`, `.cmd` | BLOCK | No (requires human judgment about source intent) | `.bat` files inherit the console's default codepage; on legacy-codepage machines (CP949 etc.) bytes >= 0x80 can break | Korean/CJK `echo` output renders as `???` or garbled characters |
| `UNICODE-BLOCK-CHAR` | Unicode box/block/emoji characters | `.ps1`, `.bat`, `.py`, `.sh` | WARN | No | Box-drawing, block-element and emoji characters can render as substitutes or `?` on legacy-codepage consoles, or corrupt the console buffer | Progress bars and status displays break |
| `PS-NO-CHCP` | PowerShell `chcp 65001` not set | `.ps1` | WARN | Yes — insert snippet at the entry point | Emitting UTF-8 characters without `chcp 65001` (or `[Console]::OutputEncoding`) can break while the console codepage is still a legacy one such as CP949 | `Write-Host` non-ASCII output is garbled from the first line |
| `PS-NO-OUTPUTENCODING` | `$OutputEncoding` not set | `.ps1` | WARN | Yes — insert snippet at the entry point | Strings sent down the pipeline may not follow the console encoding and get mangled by the default | Non-ASCII text piped to another command is replaced with `?` |
| `CRLF-LF-MIXED` | Mixed CRLF/LF | `.sh`, `.py`, `.ps1`, `.bat` | WARN | Yes — normalize `\r\n` to `\n` | CRLF inside a `.sh` makes bash interpret `\r` as part of the command and abort | `bash: ./install.sh: /bin/bash^M: bad interpreter` — the script will not run |
| `PY-NO-ENCODING-DECL` | Python `open()` missing the encoding parameter | `.py` | WARN | No | Python 3's `open()` defaults to the runtime locale encoding, so reading a UTF-8 file on a CP949 machine can raise `UnicodeDecodeError` | `UnicodeDecodeError: 'cp949' codec can't decode byte ...` |

## Autofixer scope

Only **4** rules modify files under `--fix`. The other 3 are detect-only and never touch files.

**The 4 auto-fix rules (`--fix` repairs these):**

| Rule ID | Autofix action |
|---|---|
| `BOM-MISSING` | Prepend the 3-byte UTF-8 BOM (`0xEF 0xBB 0xBF`) to the `.ps1` file |
| `CRLF-LF-MIXED` | Normalize every `\r\n` in the file to `\n` |
| `PS-NO-CHCP` | Insert a `chcp 65001 \| Out-Null` line at the `.ps1` entry point |
| `PS-NO-OUTPUTENCODING` | Insert a `$OutputEncoding = [System.Text.Encoding]::UTF8` line at the `.ps1` entry point |

**The 3 detect-only rules (manual fix required):**

| Rule ID | Why it is excluded from autofix |
|---|---|
| `CP949-NON-ASCII` | Removing non-ASCII bytes can destroy source intent — a human must decide |
| `UNICODE-BLOCK-CHAR` | Character substitution requires judgment about meaning |
| `PY-NO-ENCODING-DECL` | Source modification requires human judgment |

The autofix order is fixed: `BOM-MISSING → CRLF-LF-MIXED → PS-NO-CHCP → PS-NO-OUTPUTENCODING`. The BOM must be handled first so the PowerShell entry-point insertion positions are computed correctly. Manual fix procedures for each rule are in [FIX-GUIDE.md](./FIX-GUIDE.md).

## Scanned extensions

`.ps1`, `.bat`, `.cmd`, `.py`, `.sh`. All other extensions are excluded from the scan.
