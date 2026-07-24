# FAQ — windows-encoding-preflight-lint

## Q1. What is this?

`windows-encoding-preflight-lint` is a linter that statically scans `.ps1`, `.bat`, `.cmd`, `.py` and `.sh` files for encoding crash points before you ship them. It runs off a deterministic rule table — no LLM — as a single Python file (`enc_preflight.py`) with zero dependencies beyond the standard library. Add `--fix` and it repairs the 4 auto-fixable rules directly (autofixer mode).

---

## Q2. What problems does it actually prevent?

The class of failures that look fine on the developer's machine (macOS, English Windows) and then blow up on a user's machine running a legacy non-UTF-8 codepage — CP949 (Korean Windows), 932 (Japanese), 936 (Simplified Chinese), 1252 (Western European). Typical cases:

- **Missing BOM**: PowerShell 5.1 can misinterpret a `.ps1` without the UTF-8 BOM (the 3-byte marker at the start of the file) using the legacy ANSI codepage — CP949 on Korean Windows. A single non-ASCII comment can cause a parse error at run time.
- **Non-ASCII bytes in batch files**: bytes >= 0x80 in `.bat`/`.cmd` files can garble output on legacy-codepage consoles.
- **CRLF line endings**: a `.sh` edited on Windows can pick up `\r\n` (Windows line endings), making bash fail with `bad interpreter`-style errors.
- **Missing PowerShell encoding setup**: printing Unicode without `chcp 65001` / `$OutputEncoding` can garble console output.
- **Unicode block characters**: box-drawing characters and emoji can be substituted or corrupt the buffer on legacy-codepage consoles.
- **Missing Python `open()` encoding**: `open('file.txt')` defaults to the runtime locale encoding. Korean Windows returns CP949, so reading a UTF-8 file can raise `UnicodeDecodeError`.

These failures do not reproduce locally — they get discovered through user bug reports.

---

## Q3. Who is it for? Do I have to run it on Windows?

It is for developers whose audience includes users on CJK or other legacy-codepage Windows. **The linter itself runs on any OS.** It scans the bytes stored in files and does not care about the execution environment. The core use case is developing on macOS/Linux and checking, before you ship, "will my script actually work for a user on Korean or Japanese Windows?"

In short: **develop anywhere; if your deployment targets include legacy-codepage Windows, you need this tool.**

---

## Q4. Which files does it check, and how many rules are there?

Scanned extensions: `.ps1`, `.bat`, `.cmd`, `.py`, `.sh`. There are 7 rules in two groups.

**The 4 the autofixer (`--fix`) repairs:**

| Rule ID | What it checks | Severity |
|---|---|---|
| `BOM-MISSING` | `.ps1` missing the UTF-8 BOM | BLOCK (blocks commit/CI) |
| `CRLF-LF-MIXED` | Mixed line endings, or CRLF in a `.sh` | WARN |
| `PS-NO-CHCP` | `.ps1` missing the `chcp 65001` setting | WARN |
| `PS-NO-OUTPUTENCODING` | `.ps1` missing the `$OutputEncoding` setting | WARN |

**The 3 that are detect-only (manual fix required):**

| Rule ID | What it checks | Severity | Why excluded from autofix |
|---|---|---|---|
| `CP949-NON-ASCII` | Non-ASCII bytes in `.bat`/`.cmd` | BLOCK | Removing non-ASCII bytes can destroy source intent — human judgment required |
| `UNICODE-BLOCK-CHAR` | Box/block characters and emoji | WARN | Character substitution requires judgment about meaning |
| `PY-NO-ENCODING-DECL` | `.py` `open()` calls missing `encoding=` | WARN | Source modification requires human judgment |

One or more BLOCK violations return exit code 1, so CI/pre-commit hooks block. WARN-only runs return exit code 0 (not blocking).

---

## Q5. What about false positives?

Practical limits per rule:

- **PY-NO-ENCODING-DECL**: finds builtin `open()` calls via Python `ast` (abstract syntax tree) parsing. Calls like `os.fdopen(...)` or object methods like `obj.open(...)` are not the builtin open and are not flagged; calls passing `**kwargs` (which may set the encoding dynamically) are skipped to avoid false positives.
- **UNICODE-BLOCK-CHAR**: files that use box characters deliberately (ASCII-art comments etc.) will get a WARN. Since it is WARN, CI is not blocked.
- **CRLF-LF-MIXED**: CRLF is natural for `.bat`/`.cmd` on Windows. A `.sh` gets a WARN even for CRLF-only content.

The BLOCK rules (`BOM-MISSING`, `CP949-NON-ASCII`) are byte-level checks, so their false-positive risk is low.

---

## Q6. Is the `--fix` autofixer safe? Can it corrupt my files?

The design has safety nets:

1. **Dry-run is the default**: without an explicit `--fix`, no file is ever touched — you only get a preview of "here is what would change".
2. **Backups**: `--fix` backs each original up to a `.bak` file before modifying it. Add `--no-backup` if you do not want backups.
3. **Idempotency**: running `--fix` twice on a file that already has a BOM changes nothing the second time (safe to re-run).

After `--fix`, an automatic rescan confirms that zero violations of the 4 auto-fix rules remain. The 3 detect-only rules (`CP949-NON-ASCII`, `UNICODE-BLOCK-CHAR`, `PY-NO-ENCODING-DECL`) are never touched by `--fix`, so their violations persist after the rescan — that is normal.

---

## Q7. How do I hook it into CI and pre-commit?

The exit code contract is the key:

| Exit code | Meaning |
|---|---|
| `0` | Pass (no violations, or WARN only) |
| `1` | One or more BLOCK violations — CI failure / commit blocked |
| `2` | Argument error (no path given, etc.) |

WARN is reported but never blocks. Only BLOCK blocks.

**With the pre-commit framework** — `.pre-commit-config.yaml`:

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

**With GitHub Actions:**

```yaml
- name: Run encoding preflight
  run: python enc_preflight.py .
```

GitHub Actions automatically fails the step when it receives exit code 1.

On a Windows runner (`windows-latest`), `actions/checkout` can convert LF files to CRLF at checkout and flood you with false-positive `CRLF-LF-MIXED` WARNs. Use `ubuntu-latest`, or control line endings with `.gitattributes`. See [CI-INTEGRATION.md](./CI-INTEGRATION.md) for details.

---

## Q8. Do I need a specific Python version or extra packages?

No external packages. It only uses the Python standard library: `pathlib`, `dataclasses`, `re`, `ast`, `argparse`, `shutil`, `difflib`, and so on. It uses `@dataclass`, so Python 3.7+ is required.

No `pip install` — copy the single file (`enc_preflight.py`) into your repository and use it immediately.

---

## Q9. What does this linter NOT do?

- **It cannot catch runtime encoding errors.** This is a static pre-deployment check. Encoding paths decided dynamically at run time are not detected.
- **It does not convert CP949 bytes to UTF-8 automatically.** `CP949-NON-ASCII` detects only; the re-encoding decision belongs to a human.
- **It does not replace Unicode block characters with ASCII automatically.**
- **Inserting `chcp` into `.bat` files is not an autofix target.** The autofix targets are the 4 `.ps1`-related rules only.
