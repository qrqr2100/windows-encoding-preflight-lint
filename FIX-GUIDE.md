# Fix guide — per-violation repair procedures

This document is a copy-paste procedure guide for fixing the violations reported by `enc_preflight.py` **before you ship**. The linter tells you where the problem is; it does not tell you how to fix it. This guide fills that gap.

**How to read it:** find the rule ID after `[BLOCK]` or `[WARN]` in the linter output (e.g. `BOM-MISSING`) and jump to that section. Each section follows the order "what this violation means → how to fix it → success evidence after fixing".

> The 4 auto-fix rules (`BOM-MISSING`, `CRLF-LF-MIXED`, `PS-NO-CHCP`, `PS-NO-OUTPUTENCODING`) can also be fixed in one shot with `python enc_preflight.py --fix <path>`. The procedures below are for fixing manually, or for handling the 3 detect-only rules.

---

## Rule 1: BOM-MISSING

**[BLOCK] Target extension: `.ps1`**

### What this violation means

A `.ps1` file without the UTF-8 BOM (byte order mark — the 3 bytes `0xEF 0xBB 0xBF` at the start of the file). PowerShell 5.1 (the version built into Windows) can misinterpret a BOM-less `.ps1` using the legacy ANSI codepage. On Korean Windows that codepage is CP949; on Japanese Windows it is 932; on Chinese Windows, 936. If the script contains even one non-ASCII comment or string, execution can fail with parse errors or mojibake. On the developer's machine (macOS, Linux, English Windows, PowerShell 7) everything works fine without a BOM — which is exactly why the problem only surfaces **after** you ship.

Microsoft's PowerShell 5.1 documentation (`about_Character_Encoding`) states that without a BOM, Windows PowerShell interprets scripts using the legacy ANSI codepage.

### How to fix it

Pick one of three methods. All three produce the same result (the 3 BOM bytes prepended to the file).

**Method A: save from VS Code (simplest)**

1. Open the file in VS Code.
2. Click the spot in the bottom-right status bar that says `UTF-8`.
3. Choose **Save with Encoding** in the popup.
4. Pick **UTF-8 with BOM** from the list.

To make it permanent, add this to your VS Code `settings.json`:

```json
"[powershell]": {
    "files.encoding": "utf8bom"
}
```

**Method B: add the BOM with a Python script (for many files at once)**

```python
# fix_bom.py - add the UTF-8 BOM to .ps1 files
# Usage: python fix_bom.py script.ps1
#        python fix_bom.py ./dist   (process every .ps1 in the directory)
import sys
from pathlib import Path

UTF8_BOM = b'\xef\xbb\xbf'

def add_bom(path: Path):
    raw = path.read_bytes()
    if raw.startswith(UTF8_BOM):
        print(f"[SKIP] BOM already present: {path}")
        return
    path.write_bytes(UTF8_BOM + raw)
    print(f"[FIX]  BOM added: {path}")

target = Path(sys.argv[1])
if target.is_file():
    add_bom(target)
elif target.is_dir():
    for p in target.rglob("*.ps1"):
        add_bom(p)
```

(Note: `python enc_preflight.py --fix` in this kit performs the same BOM insertion automatically.)

**Method C: re-save with PowerShell**

```powershell
# Single file
$path = "C:\path\script.ps1"
$content = Get-Content -Path $path -Raw
[System.IO.File]::WriteAllText(
    $path,
    $content,
    [System.Text.UTF8Encoding]::new($true)   # $true = include BOM
)

# Every .ps1 file in a directory
Get-ChildItem .\dist\*.ps1 -Recurse | ForEach-Object {
    $content = Get-Content -Path $_.FullName -Raw
    [System.IO.File]::WriteAllText(
        $_.FullName,
        $content,
        [System.Text.UTF8Encoding]::new($true)
    )
}
```

### Side effects to watch

After you add a BOM, some Unix tools (`cat`, `sed`, `awk`) read the 3 BOM bytes as data, leaving an invisible character on the first line. `.ps1` is Windows-only, so unless you feed it into a Unix pipeline there is no side effect. **Never add a BOM to a `.sh` file.**

**git `.gitattributes` caution:** git can drop the BOM while converting `.ps1` line endings. Consider adding this line to `.gitattributes`:

```
*.ps1 text eol=crlf
```

### Success evidence after fixing

```
python enc_preflight.py script.ps1
```

The `BOM-MISSING` entry disappears from the output.

---

## Rule 2: CP949-NON-ASCII

**[BLOCK] Target extensions: `.bat`, `.cmd`**

### What this violation means

A `.bat` or `.cmd` file contains bytes >= 0x80 (non-ASCII bytes). On legacy-codepage consoles — CP949 on Korean Windows, 932 on Japanese, 936 on Chinese — a batch file's non-ASCII `echo` output can break: if the file is saved as UTF-8, the console interprets those bytes through its legacy codepage and prints `???` or garbled characters.

### How to fix it

Pick one of three directions.

**Direction A: replace non-ASCII characters with English (safest)**

Replace every non-ASCII string in the `.bat` (especially `echo` output and `REM` comments) with English.

```batch
REM before (problem) - message text in Korean/Japanese/Chinese
@echo <non-ASCII completion message>

REM after
@echo Installation complete
```

This never breaks in any environment.

**Direction B: switch the console codepage to UTF-8 with `chcp 65001` and save the file as UTF-8**

```batch
@echo off
chcp 65001 > nul
echo <your non-ASCII message, file saved as UTF-8>
```

The file itself must be saved in UTF-8. `chcp 65001` switches the current console session's codepage to UTF-8. Note that this works when the user has a UTF-8-capable console (Windows 10+, Windows Terminal); behavior can differ on older `cmd.exe`.

**Direction C: remove the non-ASCII parts entirely**

If only comments (`REM`) are non-ASCII, rewrite them as English comments. User-facing `echo` messages get translated to English.

### Success evidence after fixing

```
python enc_preflight.py install.bat
```

The `CP949-NON-ASCII` entry disappears.

---

## Rule 3: UNICODE-BLOCK-CHAR

**[WARN] Target extensions: `.ps1`, `.bat`, `.py`, `.sh`**

### What this violation means

The script source contains box-drawing characters (`─`, `│`, `┌`, `└`, ...), block characters (`▀`, `█`, `▓`, `░`, ...), or emoji. On legacy-codepage consoles these render as `?` or `□` substitutes, or can corrupt the console buffer. Code that draws progress bars or table borders with Unicode box characters is the usual culprit. Being WARN it does not block the release (exit code stays 0), but users on CJK/legacy-codepage consoles may see a broken screen.

### How to fix it

**Method A: replace with ASCII equivalents (most compatible)**

| Unicode character | ASCII replacement |
|---|---|
| `─`, `━` (horizontal line) | `-` |
| `│`, `┃` (vertical line) | `\|` |
| `┌`, `┐`, `└`, `┘` (corners) | `+` |
| `█`, `▓`, `▒`, `░` (blocks) | `#` or `=` |
| Emoji (`✅`, `❌`, `⚠️`, ...) | Text (`[OK]`, `[FAIL]`, `[WARN]`) |

Example:

```python
# before (problem)
print("█████░░░░░ 50%")
print("┌──────────┐")

# after
print("[#####.....] 50%")
print("+----------+")
```

**Method B: use `\uXXXX` escapes in Python (ASCII source, Unicode output)**

If you want the source file itself to stay pure ASCII while emitting Unicode at run time, use escape notation. The linter checks the actual characters stored in the file, so ASCII escape spellings are not flagged.

```python
# before (flagged - actual block characters in the source)
BAR_FULL = "█"
BAR_EMPTY = "░"

# after (source is ASCII escapes, resolved to Unicode at run time)
BAR_FULL = "\u2588"   # FULL BLOCK
BAR_EMPTY = "\u2591"  # LIGHT SHADE
```

**Method C: branch on environment detection (advanced)**

Detect at run time whether the console supports UTF-8 and branch.

```python
import sys

def supports_unicode():
    return sys.stdout.encoding and sys.stdout.encoding.lower() in ('utf-8', 'utf-16')

BAR_FULL  = "█" if supports_unicode() else "#"
BAR_EMPTY = "░" if supports_unicode() else "."
```

### Success evidence after fixing

```
python enc_preflight.py progress.py
```

The `UNICODE-BLOCK-CHAR` WARN disappears. WARN-only runs already return exit code 0, so this violation alone never changes the exit code.

---

## Rule 4: PS-NO-CHCP

**[WARN] Target extension: `.ps1`**

### What this violation means

The `.ps1` file sets neither `chcp 65001` nor `[Console]::OutputEncoding`. `chcp 65001` is the command that **switches the current console's (cmd/PowerShell window) I/O codepage to UTF-8**. Without it, printing UTF-8 characters through `Write-Host` on a console whose default is a legacy codepage (CP949 etc.) makes the console interpret UTF-8 bytes through that codepage — garbled output. `chcp` (Change Code Page) changes the Windows console I/O codepage, and 65001 is the codepage number corresponding to UTF-8.

### How to fix it

Add the following at the very top of the script (before any other code).

**Minimal setup (console output only):**

```powershell
chcp 65001 > $null
```

`> $null` hides the "Active code page: 65001" message `chcp` prints.

**More explicit (set `[Console]::OutputEncoding` directly):**

```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
```

**Both together (the most common convention):**

```powershell
chcp 65001 > $null
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
```

`chcp` acts at the console level, `[Console]::OutputEncoding` at the .NET level — they complement each other.

**If both `PS-NO-CHCP` and `PS-NO-OUTPUTENCODING` fire**, paste this bundle at the top of the script to resolve both at once:

```powershell
# Encoding preflight setup - keep at the very top of the script
chcp 65001 > $null
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
```

### Success evidence after fixing

```
python enc_preflight.py setup.ps1
```

The `PS-NO-CHCP` entry disappears from the output.

---

## Rule 5: PS-NO-OUTPUTENCODING

**[WARN] Target extension: `.ps1`**

### What this violation means

The `.ps1` file does not set `$OutputEncoding`. `$OutputEncoding` is the automatic variable controlling **the encoding PowerShell uses when passing strings to external processes through the pipeline (`|`)**. According to Microsoft's PowerShell 5.1 documentation, `$OutputEncoding` affects the encoding PowerShell uses to communicate with external programs. If it is not UTF-8, non-ASCII strings piped to another command can be mangled or truncated.

**The difference between `$OutputEncoding` and `[Console]::OutputEncoding`:**
- `[Console]::OutputEncoding`: the encoding of characters printed directly to the console (`Write-Host`)
- `$OutputEncoding`: the encoding of strings handed to other commands through the pipeline

Both must be set for non-ASCII output to be fully safe.

### How to fix it

Add this line near the top of the script:

```powershell
$OutputEncoding = [System.Text.Encoding]::UTF8
```

Or, together with rule 4, add this bundle at the very top:

```powershell
chcp 65001 > $null
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
```

### Success evidence after fixing

```
python enc_preflight.py setup.ps1
```

The `PS-NO-OUTPUTENCODING` entry disappears from the output.

---

## Rule 6: CRLF-LF-MIXED

**[WARN] Target extensions: `.sh`, `.py`, `.ps1`, `.bat`**

### What this violation means

The same file mixes CRLF (`\r\n`, Windows line endings) and LF (`\n`, Unix line endings), or a `.sh` file contains CRLF. `.sh` files must use LF only. The bash interpreter reads the trailing `\r` as part of the command, producing errors like `bash: ./install.sh: /bin/bash^M: bad interpreter` (that `^M` is the `\r` character). Editing text files on Windows defaults to CRLF, so editing a `.sh` on Windows and deploying it to Linux triggers this problem.

### How to fix it

**Method A: let git convert automatically via `.gitattributes` (applies to the whole team)**

Add this to the `.gitattributes` file at the repository root:

```
# All text files: git normalizes to LF automatically (recommended)
* text=auto

# .sh always forced to LF
*.sh text eol=lf

# .ps1 as CRLF (if edited on Windows)
*.ps1 text eol=crlf
```

**Method B: convert immediately with `dos2unix` (first aid for `.sh` files)**

```bash
# Single file
dos2unix install.sh

# Every .sh file in a directory
find ./dist -name "*.sh" -exec dos2unix {} \;
```

If `dos2unix` is unavailable, `sed` works too:

```bash
sed -i 's/\r//' install.sh
```

**Method C: convert line endings in VS Code**

1. Open the file in VS Code.
2. Click the `CRLF` or `LF` indicator in the bottom-right status bar.
3. Select `LF` and save.

**Method D: `python enc_preflight.py --fix`**

This kit's autofixer includes `CRLF-LF-MIXED` as an autofix target. `python enc_preflight.py --fix <path>` normalizes every `\r\n` to `\n`.

### Success evidence after fixing

```
python enc_preflight.py install.sh
```

The `CRLF-LF-MIXED` entry disappears.

---

## Rule 7: PY-NO-ENCODING-DECL

**[WARN] Target extension: `.py`**

### What this violation means

A Python file calls `open()` without the `encoding=` parameter. Python 3's `open()` defaults to whatever `locale.getpreferredencoding(False)` returns — on Korean Windows that is `cp949` (932/936 on Japanese/Chinese Windows). Reading a UTF-8 file can then raise `UnicodeDecodeError: 'cp949' codec can't decode byte ...`. This error does not reproduce on the developer's Mac or Linux where the default is UTF-8 — the textbook case of "it worked on my machine".

### How to fix it

State `encoding='utf-8'` explicitly in the `open()` call.

```python
# before (problem)
with open('config.txt') as f:
    data = f.read()

# after
with open('config.txt', encoding='utf-8') as f:
    data = f.read()
```

Same for writing:

```python
# before (problem)
with open('output.txt', 'w') as f:
    f.write(result)

# after
with open('output.txt', 'w', encoding='utf-8') as f:
    f.write(result)
```

**Note — `encoding='utf-8-sig'` handles the BOM**

To avoid the 3 BOM bytes ending up in your data when reading a UTF-8 file that carries a BOM, use `encoding='utf-8-sig'`. It strips the BOM automatically on read and adds it automatically on write.

```python
with open('config.txt', encoding='utf-8-sig') as f:
    data = f.read()   # no BOM in the first character
```

### What the linter checks (reference)

`PY-NO-ENCODING-DECL` finds builtin `open()` calls via Python `ast` (abstract syntax tree) parsing. `os.fdopen(...)` and object methods like `obj.open(...)` are not the builtin open and are not flagged, and calls passing the encoding dynamically via `**kwargs` are skipped to avoid false positives.

### Success evidence after fixing

```
python enc_preflight.py main.py
```

The `PY-NO-ENCODING-DECL` entry disappears.
