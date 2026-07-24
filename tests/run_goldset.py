#!/usr/bin/env python3
"""
run_goldset.py - goldset regression runner (standard library only, zero dependencies)

Runs the assembled enc_preflight.py against the known-bad / known-good /
fix before-after fixtures under tests/fixtures/ and compares the results
with the expected outcomes.

Run:
    python tests/run_goldset.py

Exit codes:
    0 - all checks passed
    1 - one or more failures
"""
import sys
import tempfile
import shutil
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent          # tests/
KIT = HERE.parent                               # kit root
FX = HERE / "fixtures"

# Load enc_preflight.py as a module (rule-function-level verification)
_spec = importlib.util.spec_from_file_location("enc_preflight", str(KIT / "enc_preflight.py"))
ep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ep)

_passed = []
_failed = []


def _check(name: str, ok: bool):
    (_passed if ok else _failed).append(name)
    print(("  PASS " if ok else "  FAIL ") + name)


def _rule_ids(path: Path):
    return [v.rule_id for v in ep.scan_file(path)]


# Target rule mapping (folder name -> rule ID)
_TARGET = {
    "bom-missing": "BOM-MISSING",
    "cp949-non-ascii": "CP949-NON-ASCII",
    "crlf-lf-mixed": "CRLF-LF-MIXED",
    "ps-no-chcp": "PS-NO-CHCP",
    "ps-no-outputencoding": "PS-NO-OUTPUTENCODING",
    "py-no-encoding-decl": "PY-NO-ENCODING-DECL",
    "unicode-block-char": "UNICODE-BLOCK-CHAR",
}

# fix before -> after name mapping
_AFTER = {
    "before_no_bom.ps1": "after_with_bom.ps1",
    "before_crlf_mixed.sh": "after_lf_only.sh",
    "before_no_chcp.ps1": "after_with_chcp.ps1",
    "before_requires_no_chcp.ps1": "after_requires_with_chcp.ps1",
    "before_no_outenc.ps1": "after_with_outenc.ps1",
    "before_no_chcp_no_outenc.ps1": "after_chcp_and_outenc.ps1",
}


def run_detection():
    print("\n[1] Detection fixtures (known-bad fires / known-good stays silent)")
    for folder, rule in _TARGET.items():
        d = FX / folder
        if not d.is_dir():
            _check(f"{folder}/ folder exists", False)
            continue
        for fp in sorted(d.iterdir()):
            if not fp.is_file():
                continue
            ids = _rule_ids(fp)
            if fp.name.startswith("bad"):
                _check(f"{folder}/{fp.name} -> {rule} fires", rule in ids)
            elif fp.name.startswith("good"):
                _check(f"{folder}/{fp.name} -> {rule} silent", rule not in ids)


def run_fix():
    print("\n[2] Autofixer: before --fix -> after byte equality")
    fixroot = FX / "fix"
    for d in sorted(p for p in fixroot.iterdir() if p.is_dir()):
        for bf in sorted(p for p in d.iterdir() if p.name.startswith("before")):
            after_name = _AFTER.get(bf.name)
            after_path = d / after_name if after_name else None
            if not after_path or not after_path.exists():
                _check(f"fix/{d.name}/{bf.name} -> after exists", False)
                continue
            tmp = Path(tempfile.mkdtemp())
            try:
                subject = tmp / ("subject" + bf.suffix)
                shutil.copy2(bf, subject)
                viols = ep.scan_file(subject)
                ep.fix_file(subject, viols, apply=True, backup=False, store_diff=False)
                produced = subject.read_bytes()
                expected = after_path.read_bytes()
                _check(f"fix/{d.name}/{bf.name} --fix == {after_name}", produced == expected)
            finally:
                shutil.rmtree(tmp)


def run_idempotency():
    print("\n[3] Idempotency (--fix twice -> no change on the second run)")
    tmp = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(FX / "fix", tmp / "fix")
        # first run
        ep.main(["--fix", "--no-backup", str(tmp / "fix")])
        snap1 = {p: p.read_bytes() for p in (tmp / "fix").rglob("*") if p.is_file()}
        # second run
        ep.main(["--fix", "--no-backup", str(tmp / "fix")])
        snap2 = {p: p.read_bytes() for p in (tmp / "fix").rglob("*") if p.is_file()}
        _check("all files byte-identical after second --fix", snap1 == snap2)
    finally:
        shutil.rmtree(tmp)


def run_dogfood():
    print("\n[4] Dogfooding (linter scanning its own source -> zero violations)")
    ids = _rule_ids(KIT / "enc_preflight.py")
    _check("enc_preflight.py self-scan: zero violations", not ids)


def main() -> int:
    print("=== windows-encoding-preflight-lint goldset regression ===")
    run_detection()
    run_fix()
    run_idempotency()
    run_dogfood()
    print("\n" + "=" * 48)
    total = len(_passed) + len(_failed)
    print(f"Result: PASS {len(_passed)} / FAIL {len(_failed)}  (total {total})")
    if _failed:
        print("Failed:", ", ".join(_failed))
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
