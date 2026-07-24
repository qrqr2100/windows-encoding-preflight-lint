#!/usr/bin/env python3
"""
enc_preflight.py - Windows Encoding Preflight Linter + Autofixer
Standard library only. Zero dependencies.

Scans .ps1 / .bat / .cmd / .py / .sh scripts BEFORE you ship them and
catches the encoding crashes that only surface on Windows machines running
a legacy non-UTF-8 codepage (CP949 Korean, 932 Japanese, 936 Simplified
Chinese, 1252 Western European), PowerShell 5.1, and CJK consoles.
Deterministic, rule-table driven, no LLM involved.

Usage (detection):
    python enc_preflight.py <path1> [<path2> ...]
    python enc_preflight.py ./dist

Usage (autofix):
    python enc_preflight.py --fix ./dist            # apply fixes (backups created automatically)
    python enc_preflight.py --fix --diff ./dist     # fix + diff preview
    python enc_preflight.py --fix --no-backup ./dist  # fix without backups
    python enc_preflight.py --diff ./dist           # dry-run + diff preview

Exit codes:
    0 - no violations (or zero auto-fixable violations remaining after autofix)
    1 - BLOCK rule violation (or auto-fixable violations remaining after --fix)
    2 - argument error

Copyright (c) Solo Bare Ground
"""

import sys
import os
import re
import ast
import shutil
import difflib
import argparse
from pathlib import Path
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

SEVERITY_BLOCK = "BLOCK"
SEVERITY_WARN = "WARN"

UTF8_BOM = b'\xef\xbb\xbf'


@dataclass
class Violation:
    rule_id: str
    severity: str        # BLOCK | WARN
    file: str
    line: Optional[int]  # None = file-level violation
    message: str


@dataclass
class RuleResult:
    violations: List[Violation] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Shared regex constants for rules (module level)
# ---------------------------------------------------------------------------

# For UNICODE-BLOCK-CHAR.
# Box drawing U+2500-U+257F / block elements U+2580-U+259F /
# misc symbols & dingbats U+2600-U+27BF / major emoji blocks U+1F000-U+1FAFF.
# Note: the range endpoints are written as \uXXXX escapes so this source file
#       does not itself carry the "high-plane Unicode literal in source" trap
#       this linter hunts (keeps the source pure ASCII -- dogfooding).
#       The re module resolves \uXXXX inside raw strings at compile time, so
#       behavior is identical.
# Limitation: the full emoji range is wider. Emoji outside these ranges and
#       ZWJ sequences are false negatives.
_RE_UNICODE_BLOCK = re.compile(
    r'[\u2500-\u257f'   # box drawing U+2500-U+257F
    r'\u2580-\u259f'    # block elements U+2580-U+259F
    r'\u2600-\u27bf'    # misc symbols, dingbats U+2600-U+27BF
    r'\U0001F000-\U0001FAFF'   # major emoji blocks
    r']'
)

# For PS-NO-CHCP: whether 'chcp 65001' or '[Console]::OutputEncoding' appears in the file.
# Note: also matches inside comments and string literals (false positives
#       possible). Precise checking would need a PowerShell AST parser --
#       out of scope. Trade-off: a false positive beats a missed detection.
_RE_PS_CHCP = re.compile(
    r'chcp\s+65001|\[Console\]::OutputEncoding',
    re.IGNORECASE
)

# For PS-NO-OUTPUTENCODING: whether '$OutputEncoding' appears in the file.
_RE_PS_OUTPUTENCODING = re.compile(r'\$OutputEncoding', re.IGNORECASE)


# ---------------------------------------------------------------------------
# Rule registry
# ---------------------------------------------------------------------------

_rules: dict = {}


def register_rule(rule_id: str, extensions: List[str]):
    """Decorator: registers a rule function."""
    def decorator(fn: Callable[[Path, bytes], RuleResult]):
        _rules[rule_id] = (fn, extensions)
        return fn
    return decorator


def _has_non_ascii(text: str) -> bool:
    """
    Whether the body contains non-ASCII characters. A leading BOM (U+FEFF)
    is excluded. The BOM bytes decode to U+FEFF (>127), but a .ps1 whose
    body is pure ASCII apart from the BOM needs no chcp/OutputEncoding,
    so excluding it avoids a false positive.
    """
    return any(ord(c) > 127 for c in text.lstrip('\ufeff'))


# --- BOM-MISSING ---
@register_rule("BOM-MISSING", [".ps1"])
def check_bom_missing(filepath: Path, raw: bytes) -> RuleResult:
    """
    PowerShell 5.1 misinterprets a BOM-less .ps1 using the legacy ANSI
    codepage (CP949 on Korean Windows). BLOCK if the UTF-8 BOM
    (0xEF 0xBB 0xBF) is absent.
    """
    result = RuleResult()
    if not raw.startswith(UTF8_BOM):
        result.violations.append(Violation(
            rule_id="BOM-MISSING",
            severity=SEVERITY_BLOCK,
            file=str(filepath),
            line=None,
            message=(
                f"{filepath.name}: UTF-8 BOM missing. "
                "PowerShell 5.1 may misinterpret this file as CP949 and crash. "
                "Prepend 0xEF 0xBB 0xBF (UTF-8 BOM) as the first 3 bytes of the file."
            )
        ))
    return result


# --- CRLF-LF-MIXED ---
@register_rule("CRLF-LF-MIXED", [".sh", ".py", ".ps1", ".bat"])
def check_crlf_lf_mixed(filepath: Path, raw: bytes) -> RuleResult:
    """
    Warn when CRLF (0x0D 0x0A) and LF (0x0A) line endings are mixed inside
    the same file. CRLF in a .sh file makes bash read \\r as part of the command.
    """
    result = RuleResult()
    has_crlf = b'\r\n' in raw
    only_lf = b'\n' in raw.replace(b'\r\n', b'')
    if has_crlf and only_lf:
        result.violations.append(Violation(
            rule_id="CRLF-LF-MIXED",
            severity=SEVERITY_WARN,
            file=str(filepath),
            line=None,
            message=(
                f"{filepath.name}: CRLF and LF line endings are mixed. "
                "CRLF in a .sh file triggers 'bad interpreter: /bin/bash^M' errors."
            )
        ))
    elif has_crlf and filepath.suffix.lower() == ".sh":
        result.violations.append(Violation(
            rule_id="CRLF-LF-MIXED",
            severity=SEVERITY_WARN,
            file=str(filepath),
            line=None,
            message=(
                f"{filepath.name}: CRLF line endings in a .sh file. "
                "May trigger 'bad interpreter' errors in bash."
            )
        ))
    return result


# --- CP949-NON-ASCII ---
@register_rule("CP949-NON-ASCII", [".bat", ".cmd"])
def check_cp949_non_ascii(filepath: Path, raw: bytes) -> RuleResult:
    """
    Report bytes >= 0x80 in .bat/.cmd files as BLOCK.
    If a 3-byte UTF-8 BOM leads the file, strip it before checking
    (avoids flagging the BOM bytes themselves). At most one finding per line.
    """
    result = RuleResult()
    payload = raw[3:] if raw.startswith(UTF8_BOM) else raw

    lines = payload.split(b'\n')
    for lineno, line in enumerate(lines, start=1):
        for col, byte in enumerate(line, start=1):
            if byte >= 0x80:
                result.violations.append(Violation(
                    rule_id="CP949-NON-ASCII",
                    severity=SEVERITY_BLOCK,
                    file=str(filepath),
                    line=lineno,
                    message=(
                        f"{filepath.name}:{lineno}: non-ASCII byte 0x{byte:02X} "
                        f"(column {col}). Risk of mojibake/crashes on CP949 consoles. "
                        "Replace Korean/CJK characters with ASCII, or "
                        "guarantee chcp 65001 plus a UTF-8-aware execution environment."
                    )
                ))
                break  # at most one finding per line
    return result


# --- UNICODE-BLOCK-CHAR ---
@register_rule("UNICODE-BLOCK-CHAR", [".ps1", ".bat", ".py", ".sh"])
def check_unicode_block_char(filepath: Path, raw: bytes) -> RuleResult:
    """
    Detect box-drawing, block-element and emoji characters; report as WARN.
    Decode as UTF-8 with errors='replace', then match _RE_UNICODE_BLOCK per line.
    Lists up to 3 unique characters per line in the message.
    """
    result = RuleResult()
    text = raw.decode('utf-8', errors='replace')
    lines = text.splitlines()

    for lineno, line in enumerate(lines, start=1):
        matches = _RE_UNICODE_BLOCK.findall(line)
        if matches:
            unique_chars = list(dict.fromkeys(matches))  # de-dup, preserving order
            display = ', '.join(f'U+{ord(c):04X}({c})' for c in unique_chars[:3])
            if len(unique_chars) > 3:
                display += ', ...'
            result.violations.append(Violation(
                rule_id="UNICODE-BLOCK-CHAR",
                severity=SEVERITY_WARN,
                file=str(filepath),
                line=lineno,
                message=(
                    f"{filepath.name}:{lineno}: box/block/emoji characters found: {display}. "
                    "May render as mojibake or '?' on CP949 consoles. "
                    "Replace with ASCII equivalents or explicitly guarantee a UTF-8 console."
                )
            ))
    return result


# --- PS-NO-CHCP ---
@register_rule("PS-NO-CHCP", [".ps1"])
def check_ps_no_chcp(filepath: Path, raw: bytes) -> RuleResult:
    """
    WARN (file-level) when a .ps1 contains non-ASCII characters but sets
    neither chcp 65001 nor [Console]::OutputEncoding.
    """
    result = RuleResult()
    text = raw.decode('utf-8', errors='replace')

    if _RE_PS_CHCP.search(text):
        return result  # setting present - no violation

    has_non_ascii = _has_non_ascii(text)
    if has_non_ascii:
        result.violations.append(Violation(
            rule_id="PS-NO-CHCP",
            severity=SEVERITY_WARN,
            file=str(filepath),
            line=None,
            message=(
                f"{filepath.name}: contains non-ASCII characters but sets neither "
                "'chcp 65001' nor '[Console]::OutputEncoding'. "
                "Write-Host output may break on CP949 consoles. "
                "Consider adding 'chcp 65001 | Out-Null' at the top of the script."
            )
        ))
    return result


# --- PS-NO-OUTPUTENCODING ---
@register_rule("PS-NO-OUTPUTENCODING", [".ps1"])
def check_ps_no_outputencoding(filepath: Path, raw: bytes) -> RuleResult:
    """
    WARN (file-level) when a .ps1 contains non-ASCII characters but does not
    set $OutputEncoding.
    """
    result = RuleResult()
    text = raw.decode('utf-8', errors='replace')

    if _RE_PS_OUTPUTENCODING.search(text):
        return result  # setting present - no violation

    has_non_ascii = _has_non_ascii(text)
    if has_non_ascii:
        result.violations.append(Violation(
            rule_id="PS-NO-OUTPUTENCODING",
            severity=SEVERITY_WARN,
            file=str(filepath),
            line=None,
            message=(
                f"{filepath.name}: contains non-ASCII characters but does not set "
                "'$OutputEncoding'. Non-ASCII text may be replaced with '?' in "
                "pipeline output. Consider adding "
                "'$OutputEncoding = [System.Text.Encoding]::UTF8' at the top of the script."
            )
        ))
    return result


# --- PY-NO-ENCODING-DECL (ast-based, fixround2) ---
class _OpenEncodingVisitor(ast.NodeVisitor):
    """
    Walk Call nodes and collect builtin open() calls that lack the encoding=
    keyword.
      - Only func nodes that are ast.Name with id == 'open' (the builtin open).
      - ast.Attribute (x.open()) is excluded - method calls are not builtin open.
      - Calls passing **kwargs (keyword with arg=None) may set encoding
        dynamically -> skipped to avoid false positives.
    """
    def __init__(self):
        self.violations_raw: List[Tuple[int, str]] = []

    def visit_Call(self, node: ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == 'open':
            has_double_star = any(kw.arg is None for kw in node.keywords)
            if not has_double_star:
                has_encoding = any(kw.arg == 'encoding' for kw in node.keywords)
                if not has_encoding:
                    self.violations_raw.append((
                        node.lineno,
                        "open() call without an encoding= argument. "
                        "May raise UnicodeDecodeError on CP949 environments. "
                        "Be explicit, e.g. open('file.txt', encoding='utf-8')."
                    ))
        self.generic_visit(node)


@register_rule("PY-NO-ENCODING-DECL", [".py"])
def check_py_no_encoding_decl(filepath: Path, raw: bytes) -> RuleResult:
    """
    Detect missing open() encoding= via ast.parse + NodeVisitor (WARN).
    Fixes at the root the nested-paren / string-literal / comment false
    positives that a regex could not handle. Files with syntax errors fall
    back gracefully (report the parse failure, then skip).
    """
    result = RuleResult()
    try:
        source = raw.decode('utf-8', errors='replace')
    except Exception:
        source = raw.decode('latin-1', errors='replace')

    try:
        tree = ast.parse(source, filename=str(filepath))
    except SyntaxError as e:
        result.violations.append(Violation(
            rule_id="PY-NO-ENCODING-DECL",
            severity=SEVERITY_WARN,
            file=str(filepath),
            line=getattr(e, 'lineno', None),
            message=(
                f"{filepath.name}: ast parse failed - SyntaxError: {e.msg} "
                "(file has syntax errors; skipping PY-NO-ENCODING-DECL detection)."
            )
        ))
        return result

    visitor = _OpenEncodingVisitor()
    visitor.visit(tree)
    for lineno, msg_suffix in visitor.violations_raw:
        result.violations.append(Violation(
            rule_id="PY-NO-ENCODING-DECL",
            severity=SEVERITY_WARN,
            file=str(filepath),
            line=lineno,
            message=f"{filepath.name}:{lineno}: {msg_suffix}"
        ))
    return result


# ---------------------------------------------------------------------------
# File scan engine
# ---------------------------------------------------------------------------

SUPPORTED_EXTENSIONS = {".ps1", ".bat", ".cmd", ".py", ".sh"}


def scan_file(filepath: Path) -> List[Violation]:
    """Scan a single file with every applicable rule and return the violations."""
    violations: List[Violation] = []

    if filepath.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return violations

    try:
        raw = filepath.read_bytes()
    except OSError as e:
        violations.append(Violation(
            rule_id="READ-ERROR",
            severity=SEVERITY_WARN,
            file=str(filepath),
            line=None,
            message=f"File read failed: {e}"
        ))
        return violations

    for rule_id, (fn, extensions) in _rules.items():
        if filepath.suffix.lower() in extensions:
            result = fn(filepath, raw)
            violations.extend(result.violations)

    return violations


def scan_path(target: str) -> List[Violation]:
    """Recursively scan a path (file or directory)."""
    all_violations: List[Violation] = []
    p = Path(target)

    if p.is_file():
        all_violations.extend(scan_file(p))
    elif p.is_dir():
        for fp in sorted(p.rglob("*")):
            if fp.is_file():
                all_violations.extend(scan_file(fp))
    else:
        print(f"[ERROR] Path not found: {target}", file=sys.stderr)

    return all_violations


# ---------------------------------------------------------------------------
# Report output
# ---------------------------------------------------------------------------

def print_report(violations: List[Violation]) -> None:
    """Print the violation list in a human-readable format."""
    if not violations:
        print("[OK] No encoding violations.")
        return

    block_count = sum(1 for v in violations if v.severity == SEVERITY_BLOCK)
    warn_count = sum(1 for v in violations if v.severity == SEVERITY_WARN)

    print(f"\n=== enc_preflight results: {block_count} BLOCK / {warn_count} WARN ===\n")

    for v in violations:
        loc = f":{v.line}" if v.line is not None else ""
        print(f"[{v.severity}] {v.rule_id}  {v.file}{loc}")
        print(f"       {v.message}")
        print()

    print(f"Total: BLOCK {block_count} / WARN {warn_count}")
    if block_count > 0:
        print("BLOCK violations present. Fix before shipping.")


# ---------------------------------------------------------------------------
# Autofixer (--fix)
# ---------------------------------------------------------------------------

@dataclass
class FixResult:
    """Result of the fixes applied to one file."""
    file: str
    rule_id: str
    changed: bool                   # True = actually changed / False = already clean (idempotent)
    detail: str
    before: Optional[bytes] = None  # only populated with --diff
    after: Optional[bytes] = None


_PS_CHCP_SNIPPET = "chcp 65001 | Out-Null\n"
_PS_OE_SNIPPET = "$OutputEncoding = [System.Text.Encoding]::UTF8\n"


def fix_bom_missing(fp: Path, raw: bytes, *, store_diff: bool = False) -> Tuple[FixResult, bytes]:
    """BOM-MISSING autofix: prepend the 3-byte UTF-8 BOM. No-op if already present (idempotent)."""
    if raw.startswith(UTF8_BOM):
        return FixResult(str(fp), "BOM-MISSING", False,
                         "BOM already present - no change (idempotent)"), raw
    new_raw = UTF8_BOM + raw
    return FixResult(
        str(fp), "BOM-MISSING", True, "prepend 3-byte UTF-8 BOM",
        before=raw if store_diff else None,
        after=new_raw if store_diff else None,
    ), new_raw


def fix_crlf_lf_mixed(fp: Path, raw: bytes, *, store_diff: bool = False) -> Tuple[FixResult, bytes]:
    """CRLF-LF-MIXED autofix: normalize every \\r\\n to \\n. No-op if none (idempotent)."""
    if b'\r\n' not in raw:
        return FixResult(str(fp), "CRLF-LF-MIXED", False,
                         "no CRLF - no change (idempotent)"), raw
    replaced_count = raw.count(b'\r\n')
    new_raw = raw.replace(b'\r\n', b'\n')
    return FixResult(
        str(fp), "CRLF-LF-MIXED", True,
        f"normalize \\r\\n -> \\n ({replaced_count} lines)",
        before=raw if store_diff else None,
        after=new_raw if store_diff else None,
    ), new_raw


def _split_bom(raw: bytes) -> Tuple[bytes, bytes]:
    """Split the BOM from the body."""
    if raw.startswith(UTF8_BOM):
        return UTF8_BOM, raw[3:]
    return b'', raw


def fix_ps_no_chcp(fp: Path, raw: bytes, *, store_diff: bool = False) -> Tuple[FixResult, bytes]:
    """
    PS-NO-CHCP autofix: insert 'chcp 65001 | Out-Null' at the entry point.
    No-op if chcp/OutputEncoding is already present (idempotent).
    If the first line is a #Requires directive, insert after it.
    """
    text = raw.decode('utf-8', errors='replace')
    if _RE_PS_CHCP.search(text):
        return FixResult(str(fp), "PS-NO-CHCP", False,
                         "chcp/OutputEncoding already present - no change (idempotent)"), raw

    bom, body = _split_bom(raw)
    body_text = body.decode('utf-8', errors='replace')
    lines = body_text.splitlines(keepends=True)

    insert_at = 0
    if lines and lines[0].lstrip().startswith('#Requires'):
        insert_at = 1

    lines.insert(insert_at, _PS_CHCP_SNIPPET)
    new_raw = bom + ''.join(lines).encode('utf-8')

    return FixResult(
        str(fp), "PS-NO-CHCP", True,
        f"insert 'chcp 65001 | Out-Null' before line {insert_at + 1}",
        before=raw if store_diff else None,
        after=new_raw if store_diff else None,
    ), new_raw


def fix_ps_no_outputencoding(fp: Path, raw: bytes, *, store_diff: bool = False) -> Tuple[FixResult, bytes]:
    """
    PS-NO-OUTPUTENCODING autofix: insert '$OutputEncoding = ...' at the entry
    point. No-op if already present (idempotent). If a chcp line exists,
    insert right after it (fixed ordering).
    """
    text = raw.decode('utf-8', errors='replace')
    if _RE_PS_OUTPUTENCODING.search(text):
        return FixResult(str(fp), "PS-NO-OUTPUTENCODING", False,
                         "$OutputEncoding already present - no change (idempotent)"), raw

    bom, body = _split_bom(raw)
    body_text = body.decode('utf-8', errors='replace')
    lines = body_text.splitlines(keepends=True)

    insert_at = 0
    for i, line in enumerate(lines):
        if _RE_PS_CHCP.search(line):
            insert_at = i + 1
            break
    else:
        if lines and lines[0].lstrip().startswith('#Requires'):
            insert_at = 1

    lines.insert(insert_at, _PS_OE_SNIPPET)
    new_raw = bom + ''.join(lines).encode('utf-8')

    return FixResult(
        str(fp), "PS-NO-OUTPUTENCODING", True,
        f"insert '$OutputEncoding = ...' at line {insert_at + 1}",
        before=raw if store_diff else None,
        after=new_raw if store_diff else None,
    ), new_raw


# Auto-fixable rules -> (fix function, applicable extensions). Order = application order (fixed).
# CP949-NON-ASCII, UNICODE-BLOCK-CHAR and PY-NO-ENCODING-DECL are detect-only (not listed here).
_FIX_DISPATCH = [
    ("BOM-MISSING",          (fix_bom_missing,          {".ps1"})),
    ("CRLF-LF-MIXED",        (fix_crlf_lf_mixed,        {".sh", ".py", ".ps1", ".bat"})),
    ("PS-NO-CHCP",           (fix_ps_no_chcp,           {".ps1"})),
    ("PS-NO-OUTPUTENCODING", (fix_ps_no_outputencoding, {".ps1"})),
]

_FIXABLE_RULE_IDS = {"BOM-MISSING", "CRLF-LF-MIXED", "PS-NO-CHCP", "PS-NO-OUTPUTENCODING"}
_DETECT_ONLY_RULE_IDS = {"CP949-NON-ASCII", "UNICODE-BLOCK-CHAR", "PY-NO-ENCODING-DECL"}


def fix_file(
    fp: Path,
    violations: List[Violation],
    *,
    apply: bool,
    backup: bool,
    store_diff: bool,
) -> List[FixResult]:
    """
    Apply the auto-fixable rules to one file in sequence.
    Order: BOM-MISSING -> CRLF-LF-MIXED -> PS-NO-CHCP -> PS-NO-OUTPUTENCODING.
    apply=False = dry-run (compute/preview only).
    """
    file_rule_ids = {v.rule_id for v in violations if str(v.file) == str(fp)}
    fixable = [(rid, disp) for rid, disp in _FIX_DISPATCH if rid in file_rule_ids]
    if not fixable:
        return []

    try:
        raw = fp.read_bytes()
    except OSError as e:
        return [FixResult(str(fp), "READ-ERROR", False, f"read failed: {e}")]

    results: List[FixResult] = []
    current_raw = raw

    for rule_id, (fix_fn, allowed_exts) in fixable:
        if fp.suffix.lower() not in allowed_exts:
            continue
        result, new_raw = fix_fn(fp, current_raw, store_diff=store_diff)
        results.append(result)
        if result.changed:
            current_raw = new_raw

    if apply and any(r.changed for r in results):
        if backup:
            bak_path = fp.with_suffix(fp.suffix + ".bak")
            shutil.copy2(fp, bak_path)
            print(f"[BACKUP] {fp} -> {bak_path}")
        fp.write_bytes(current_raw)
        for r in results:
            if r.changed:
                print(f"[FIX] {fp} - {r.rule_id}: {r.detail}")
    elif not apply:
        for r in results:
            if r.changed:
                print(f"[FIX-PREVIEW] {fp} - {r.rule_id}: {r.detail}")

    return results


def _print_diff(fix_results: List[FixResult]) -> None:
    """With --diff, print a unified diff of the before/after states (max 60 lines)."""
    for r in fix_results:
        if not r.changed or r.before is None or r.after is None:
            continue
        before_lines = r.before.decode('utf-8', errors='replace').splitlines(keepends=True)
        after_lines = r.after.decode('utf-8', errors='replace').splitlines(keepends=True)
        diff = list(difflib.unified_diff(
            before_lines, after_lines,
            fromfile=f"{r.file} (before)",
            tofile=f"{r.file} (after)",
            lineterm="",
        ))
        if diff:
            print(f"\n--- diff: {r.rule_id} ({r.file}) ---")
            for line in diff[:60]:
                print(line)
            if len(diff) > 60:
                print(f"... ({len(diff) - 60} more lines omitted)")


def _rescan_after_fix(targets: List[str]) -> List[Violation]:
    """Automatic rescan after --fix."""
    vs: List[Violation] = []
    for t in targets:
        vs.extend(scan_path(t))
    return vs


def _print_rescan_result(vs: List[Violation]) -> int:
    """
    Print the rescan result and return the exit code.
    rc=1 if violations of the 4 auto-fix rules remain. Detect-only leftovers
    are INFO (do not affect rc).
    """
    fix_remaining = [v for v in vs if v.rule_id in _FIXABLE_RULE_IDS]
    detect_remaining = [v for v in vs if v.rule_id in _DETECT_ONLY_RULE_IDS]

    print("\n=== Re-verification ===")
    if not fix_remaining:
        print("[OK] Remaining violations for the 4 auto-fix rules: 0 (fix complete)")
    else:
        print(f"[WARN] Remaining violations for the 4 auto-fix rules: {len(fix_remaining)} (fix failed - check manually)")
        for v in fix_remaining:
            print(f"  [{v.severity}] {v.rule_id}  {v.file}")

    if detect_remaining:
        print(f"[INFO] Detect-only violations remain: {len(detect_remaining)} (not auto-fixable - check manually)")
        for v in detect_remaining:
            loc = f":{v.line}" if v.line is not None else ""
            print(f"  [{v.severity}] {v.rule_id}  {v.file}{loc}")

    return 1 if fix_remaining else 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="enc_preflight",
        description=(
            "Windows encoding preflight linter + autofixer. Detection-only "
            "(dry-run) by default; files are modified only when --fix is given."
        ),
        epilog=(
            "Examples:\n"
            "  python enc_preflight.py ./dist                # detect only\n"
            "  python enc_preflight.py --fix ./dist          # apply fixes (auto backup)\n"
            "  python enc_preflight.py --fix --diff ./dist   # fix + diff\n"
            "  python enc_preflight.py --fix --no-backup ./dist  # fix without backups\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("targets", nargs="+", metavar="PATH",
                   help="file(s) or directory(ies) to scan/fix (multiple allowed)")
    p.add_argument("--fix", action="store_true", default=False,
                   help="actually modify files. Without it, dry-run (no file changes)")
    p.add_argument("--no-backup", action="store_true", default=False,
                   help="skip .bak backups. Use together with --fix. Default = create backups")
    p.add_argument("--diff", action="store_true", default=False,
                   help="print before/after diffs. In dry-run mode shows a preview diff")
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    apply = args.fix
    backup = not args.no_backup
    show_diff = args.diff

    if apply:
        print(f"[enc_preflight --fix] Modifying files. Backups={'on' if backup else 'off'}")
    else:
        print("[enc_preflight] dry-run (detection only). No files will be modified.")
        print("To actually fix: python enc_preflight.py --fix <path>\n")

    # Initial scan
    all_violations: List[Violation] = []
    for t in args.targets:
        all_violations.extend(scan_path(t))

    # Group violations per file
    file_violations = defaultdict(list)
    for v in all_violations:
        file_violations[v.file].append(v)

    # Per-file fix, or dry-run preview
    all_fix_results: List[FixResult] = []
    for file_str, viols in file_violations.items():
        fp = Path(file_str)
        if fp.is_symlink():
            continue
        all_fix_results.extend(fix_file(
            fp, viols, apply=apply, backup=backup, store_diff=show_diff,
        ))

    if show_diff:
        _print_diff(all_fix_results)

    if apply:
        # Rescan to confirm idempotency and remaining violations
        rescan_vs = _rescan_after_fix(args.targets)
        return _print_rescan_result(rescan_vs)

    # dry-run: full detection report
    print_report(all_violations)
    fixable_changed = sum(1 for r in all_fix_results if r.changed)
    if fixable_changed:
        print(f"\nPending fixes: {fixable_changed}. To apply: python enc_preflight.py --fix <path>")
    return 1 if any(v.severity == SEVERITY_BLOCK for v in all_violations) else 0


if __name__ == "__main__":
    sys.exit(main())
