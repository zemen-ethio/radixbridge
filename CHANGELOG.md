# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Planned

- Detect-and-retry for detected RRNS faults (`--retries`, `RRNSFault`).
- Static range/interval analysis; compile-time overflow diagnostics.
- `--ecc n,t` and `--importance` for post-ECC evidence.
- `chronon-phase` carrier and `--sigma-ps`.
- Directory-independent self-test and 1,614-check suite.
- Exhaustive 2^19 verification of the 12-trit ↔ 19-bit mapping.

See [docs/ROADMAP.md](docs/ROADMAP.md).

---

## [0.1.0] — 2026-12-03

The first documented public snapshot of the NBX reference toolchain.

### Added

- **NBX compiler and VM** (`nbx.py`):
  - `.rx` lexer and recursive-descent parser.
  - Cost-model domain planner with `auto`, `binary`, and `native` policies.
  - Three-address IR tagged `N` (native residue island) or `B` (binary).
  - Virtual machine with lazy `ENC` / `DEC` Radix Bridge crossings.
  - `enc`, `dec`, `native_ops`, `binary_ops`, `cost`, `range_fault`, and
    `silent_corruption` statistics.
- **Residue arithmetic**:
  - RNS / RRNS with CRT reconstruction and signed range handling.
  - Modulus selection with `margin` and `channels` strategies.
  - Single-fault correction with two redundant channels; `ok` / `corrected` / `detected`
    decode states.
- **Carrier models**: `ideal` (32 levels), `voltage` (8 levels, saturating), and `photonic`
  (32 levels, phase-wrapping).
- **Commands**: `selftest`, `ir`, `bench`, `run`, and `sweep`.
- **Phase 0 simulator** (`radix_bridge_sim.py`):
  - Analytic SER table and Monte Carlo with Gray vs natural coding.
  - Level Training, Adaptive Radix, and Binary Safe Mode.
  - Lossless bit ↔ symbol packing analysis.
  - Photonic phase addition/multiplication and level-slip table.
- **Examples**: `hello.rx`, `poly.rx`, `hash.rx`, and `tiny.rx`.
- **Specification**: SOP-NB-ARCH-003 v2.1 under `docs/`.
- **Documentation**: README, architecture, language, CLI reference, results, roadmap, FAQ,
  contributing guide, code of conduct, security policy, citation metadata, and MIT license.
- **Automation**: GitHub Actions CI and issue/PR templates.

### Changed

- Repository layout cleaned to a single canonical root project. The duplicate
  `nbx-toolchain/nbx/` copy and `nbx-toolchain.zip` were removed; `examples/` now ships at the
  repository root so `python nbx.py selftest` works from the root.
- Version references updated from SOP-NB-ARCH-002 to SOP-NB-ARCH-003 v2.1.
- Photonic index-phase multiplication is now verified for all primes 3–31 (previously six
  primes were tested).
- Console report strings converted to ASCII (`+/-`, `~`) to avoid `UnicodeEncodeError` on
  Windows legacy code pages.

### Known limitations

- RRNS detects but does not retry; a detected fault is still returned as a value (SOP F-1).
- Overflow can be silently miscorrected with two redundant channels (SOP F-2).
- Self-test resolves `examples/` relative to the current directory (SOP F-3).
- Packing verification covers one 19-bit example, not the full 2^19 space (SOP F-4).
- No `chronon-phase`, `--ecc`, or `--importance` support (SOP F-5, F-6).
- Cost constants are uncalibrated model units (SOP DR-7).

---

## Versioning notes

- The code snapshot is `0.1.0`.
- SOP-NB-ARCH-003 v2.1 refers to its companion code as "RADIXBRIDGE v0.2". The v0.2 changes
  are not part of this release; the discrepancy is documented in the README and roadmap.
