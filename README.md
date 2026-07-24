# windows-encoding-preflight-lint

Windows encoding preflight linter + autofixer. Scans `.ps1`, `.bat`, `.cmd`, `.py` and `.sh` scripts **before you ship them** and blocks the encoding crashes that only surface on Windows machines running a legacy non-UTF-8 codepage — CP949 (Korean), 932 (Japanese), 936 (Simplified Chinese), 1252 (Western European) — on PowerShell 5.1, and on CJK consoles. Deterministic, rule-table driven, no LLM, and zero dependencies beyond the Python standard library.

## What it is

`enc_preflight.py` is a single-file linter that statically scans scripts and CLI kits for encoding crash points before deployment. It covers the `.ps1`, `.bat`, `.cmd`, `.py` and `.sh` extensions and applies 7 rules that catch, in one command, the breakage and crashes that would otherwise only show up after release. Add `--fix` and it repairs the 4 auto-fixable rules directly (autofixer mode).

## Why you need it — why BOM/CP949 crashes only surface after deployment

Developers usually write scripts on macOS or English Windows (UTF-8 locale). In those environments nothing looks wrong even without a BOM, because Python, bash and editors auto-detect UTF-8. But Windows PowerShell 5.1 on a legacy-codepage machine can misinterpret a BOM-less `.ps1` using the local ANSI codepage — CP949 on Korean Windows, 932 on Japanese, 936 on Chinese. A single non-ASCII comment or one path string is enough to cause parse errors or mojibake on the user's machine.

If `chcp 65001` and `$OutputEncoding` are not set at the top of a script, Unicode output can break on the console; and if a `.sh` file edited on Windows picks up CRLF line endings, bash fails with `bad interpreter`-style errors. These failures never reproduce on the developer's own machine — they are discovered through user bug reports. A static pre-deployment check is effectively the only line of defense.

## Who it is for

Developers who ship CLI kits, scripts or tools to users on Windows machines with CJK or other legacy codepages (Korea, Japan, China — and any locale where the ANSI codepage is not UTF-8). Especially relevant when you target a general audience that includes Windows users. **The linter itself runs on any OS** — it inspects the bytes stored in the files and does not care about the execution environment. The core use case: developing on macOS/Linux and asking, before you ship, "will my script actually work for a user on Korean or Japanese Windows?"

## Install / run

There is no installation step. Drop the single `enc_preflight.py` file into your repository root and run it. No `pip install`.

```bash
# Detect (dry-run - no files modified)
python enc_preflight.py ./dist

# Scan a single file
python enc_preflight.py install.ps1

# Autofix (backups created automatically before modifying)
python enc_preflight.py --fix ./dist

# Autofix + before/after diff preview
python enc_preflight.py --fix --diff ./dist
```

**Exit codes**

| Exit code | Meaning |
|---|---|
| `0` | Pass (no violations, or WARN only) |
| `1` | One or more BLOCK violations — CI failure / commit blocked |
| `2` | Argument error (no path given, etc.) |

Any BLOCK violation returns exit code 1, so CI and pre-commit hooks block the release. WARN-only runs return exit code 0 (not blocking).

- Requirements: Python 3.7+ (uses `@dataclass`). No external packages.
- Rule details: [RULES.md](./RULES.md). First run: [QUICKSTART.md](./QUICKSTART.md). CI wiring: [CI-INTEGRATION.md](./CI-INTEGRATION.md). Per-violation fixes: [FIX-GUIDE.md](./FIX-GUIDE.md).

## License

See [LICENSE](./LICENSE) for details and [NOTICE](./NOTICE) for third-party component notices.

Copyright (c) Solo Bare Ground
