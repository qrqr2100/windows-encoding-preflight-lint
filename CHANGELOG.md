<!--
  CHANGELOG — windows-encoding-preflight-lint
  (Windows encoding preflight linter + autofixer)

  Why this file exists:
    A CHANGELOG records "what changed and when" in a human-readable form.
    Open it before first use to see at a glance what this version contains.
    When the kit is updated later, it is the reference point for tracking
    what changed — no need to open every file to find out what is inside.

  Format: Keep a Changelog (keepachangelog.com) / Versioning: Semantic Versioning (semver.org)
  Reverse chronological: the newest version comes first.

  Copyright (c) Solo Bare Ground
-->

# Changelog

Notable changes to windows-encoding-preflight-lint.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) / Versioning: [Semantic Versioning](https://semver.org/)

---

## [1.0.0] - 2026-07-24

Initial release — a linter kit that scans `.ps1`, `.bat`, `.cmd`, `.py` and `.sh` scripts before deployment and catches the encoding crashes that only surface on Windows machines running a legacy non-UTF-8 codepage (CP949 Korean, 932 Japanese, 936 Simplified Chinese, 1252 Western European) and on CJK consoles. Seven detection rules, four autofix rules, and CI integration guides.

### Added

#### Linter core (7 detection rules)

- **Spec and implementation of the 7 detection rules** — `enc_preflight.py`
  - `BOM-MISSING` (BLOCK): detects a missing UTF-8 BOM in `.ps1` files.
  - `CP949-NON-ASCII` (BLOCK): detects non-ASCII bytes in `.bat`/`.cmd` files.
  - `UNICODE-BLOCK-CHAR` (WARN): detects Unicode box/block/emoji characters.
  - `PS-NO-CHCP` (WARN): detects `.ps1` files that never set `chcp 65001`.
  - `PS-NO-OUTPUTENCODING` (WARN): detects `.ps1` files that never set `$OutputEncoding`.
  - `CRLF-LF-MIXED` (WARN): detects mixed CRLF/LF in `.sh`/`.py`/`.ps1`/`.bat` files.
  - `PY-NO-ENCODING-DECL` (WARN): detects Python `open()` calls missing the encoding parameter (ast-based).
  - One or more BLOCK violations return exit code 1 (fails the CI build). No violations / WARN only returns exit code 0.

- **Rule-table spec document** — rule IDs, targets, severities, autofix eligibility, rationale, and symptoms.

- **README** — what it is, why it matters (why BOM/CP949 crashes surface only after release), who it is for, install/run.

#### Autofixer (4 autofix rules)

- **`--fix` mode and autofixer** — built into `enc_preflight.py`.
  - Default behavior = dry-run (no `--fix`, no file changes).
  - `--fix`: actually modify files. `--no-backup`: skip `.bak` backups (backups are on by default). `--diff`: unified diff preview of before/after.
  - The 4 autofix rules: `BOM-MISSING` (prepend 3-byte BOM), `CRLF-LF-MIXED` (normalize `\r\n` to `\n`), `PS-NO-CHCP` (insert the `chcp 65001` snippet at the entry point), `PS-NO-OUTPUTENCODING` (insert the `$OutputEncoding` snippet at the entry point).
  - The 3 detect-only rules (`CP949-NON-ASCII`, `UNICODE-BLOCK-CHAR`, `PY-NO-ENCODING-DECL`) are never modified — no file changes.
  - Idempotent by design: re-running on already-fixed files changes nothing. Automatic rescan after `--fix` confirms remaining violations.

#### CI integration

- **pre-commit hook (plain git hook)** — `ci/pre-commit` copy-paste script. Runs only on staged target extensions; blocks the commit on BLOCK violations.
- **pre-commit framework** — `.pre-commit-config.yaml` copy-paste config.
- **GitHub Actions workflow** — `.github/workflows/encoding-preflight.yml` copy-paste YAML. push/PR triggers; exit code 1 fails the CI build.
- **Exit code contract table** — 0 (pass) / 1 (BLOCK violation) / 2 (argument error).

#### Kit contents

- **Goldset fixture corpus** — known-bad/known-good regression fixtures per rule plus autofixer before/after idempotency fixtures (`tests/fixtures/`).
- **Per-violation fix guide** — copy-paste commands to actually repair each rule violation the linter reports.
- **FAQ** — frequently asked questions for first-time users.
- **CHEATSHEET** — summary card of commands, rule IDs and options.
- **LICENSE / NOTICE** — copyright notices (Solo Bare Ground).
- **HTML user guide** — offline guide viewable in a browser.
- **QUICKSTART** — the shortest path from unboxing to a first run.
