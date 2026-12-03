<div align="center">

# RADIXBRIDGE

### A compiler, virtual machine, and channel simulator for native-valued computing

[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![Self-test](https://img.shields.io/badge/self--test-1%2C106%20checks-brightgreen.svg)](docs/RESULTS.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Status](https://img.shields.io/badge/status-research%20prototype-orange.svg)](docs/ROADMAP.md)
[![Specification](https://img.shields.io/badge/SOP--NB--ARCH--003-v2.1-purple.svg)](docs/SOP-NB-ARCH-003-v2.1.html)

**Software model only.** This repository proves the logic of a multi-valued, residue-based
computing architecture and exposes its trade-offs. It is not silicon, optics, or a hardware
measurement. Every cost figure is reported in *model units*.

</div>

---

## Overview

RADIXBRIDGE explores a simple question:

> If a physical carrier can hold more than two reliable states, can a compiler keep arithmetic
> in that native domain and cross into binary only when it must?

The project implements that idea end to end:

- **NBX**, a compiler and virtual machine for a small language (`.rx`) whose arithmetic is
  planned across two domains: **N** (native residue islands) and **B** (binary).
- **RRNS arithmetic** — redundant residue number systems with carry-free `+`, `-`, `*`,
  Chinese Remainder Theorem (CRT) reconstruction, and single-fault correction.
- **A Radix Bridge model** — lazy `ENC` (binary → native) and `DEC` (native → binary)
  crossings, priced by a crossing-aware cost model.
- **A Phase 0 channel simulator** — analytic and Monte Carlo symbol-error rates, Gray coding,
  level training, adaptive radix selection, lossless packing, and photonic phase arithmetic.

The architecture follows **SOP-NB-ARCH-003 v2.1**. The specification is included at
[`docs/SOP-NB-ARCH-003-v2.1.html`](docs/SOP-NB-ARCH-003-v2.1.html). This code snapshot is the
**v0.1 reference toolchain**; the v0.2 extensions named in the SOP are tracked in the
[roadmap](docs/ROADMAP.md) and are not claimed as implemented here.

---

## Architecture at a glance

```mermaid
flowchart LR
    SRC[".rx source"] --> LEX["Lexer"]
    LEX --> PARSE["Parser / AST"]
    PARSE --> PLAN["Domain planner<br/>crossing-aware cost model"]
    PLAN --> IR["Three-address IR<br/>N = native, B = binary"]
    IR --> VM["Virtual machine<br/>lazy bridge crossings"]
    VM --> OUT["Program output"]
    PLAN -.-> REPORT["Domain plan /<br/>explanation"]
```

The central rule is **Convert-Late, Convert-Rare**: information stays in the native domain as
long as the modelled benefit exceeds the cost of crossing the Radix Bridge.

```mermaid
flowchart TB
    subgraph BINARY["Binary compatibility domain"]
        APP["Applications"] --> LIB["OS / libc / drivers"]
        LIB --> FW["Firmware"]
    end
    subgraph BRIDGE["Layer N2.5 — Radix Bridge"]
        ENC["ENC: binary → native"]
        DEC["DEC: native → binary"]
    end
    subgraph NATIVE["Native domain (model)"]
        N1["N1 carrier<br/>ideal · voltage · photonic"] --> N2["N2 residue islands<br/>RNS / RRNS + - *"]
    end
    FW <--> ENC
    ENC <--> N2
    N2 <--> DEC
    DEC <--> FW
```

Full details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Quick start

**Requirements:** Python 3.8+ and NumPy (NumPy is used by the simulator only).

```bash
git clone https://github.com/zemen-ethio/RADIXBRIDGE.git
cd RADIXBRIDGE
python -m pip install -r requirements.txt

# 1,106 correctness checks: CRT round-trip, RRNS single-fault correction, policy equivalence
python nbx.py selftest

# Show the domain plan and generated IR for a loop with a native accumulator
python nbx.py ir examples/poly.rx

# Compare binary, forced-native, and planner-chosen execution
python nbx.py bench examples/poly.rx

# Execute on a noisy photonic carrier with two redundant RRNS channels
python nbx.py run examples/hello.rx --carrier photonic --noise 1 --redundant 2

# Level Training + Adaptive Radix + Binary Safe Mode
python radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40
```

> On Windows, use `python` instead of `python3`. The code writes ASCII-only console output so it
> runs under legacy code pages as well as UTF-8 terminals.

### What the commands do

| Command | Purpose |
|---|---|
| `python nbx.py selftest` | Runs the built-in correctness suite. |
| `python nbx.py ir FILE.rx` | Prints the domain plan and three-address IR. |
| `python nbx.py bench FILE.rx` | Compares `binary`, `native`, and `auto` policies. |
| `python nbx.py run FILE.rx` | Executes a program and prints an NBX report. |
| `python nbx.py sweep FILE.rx` | Sweeps redundant channels over many noise seeds. |
| `python radix_bridge_sim.py` | Analytic SER table for radices 2–16. |
| `python radix_bridge_sim.py --radix R` | Monte Carlo SER, with Gray vs natural coding. |
| `python radix_bridge_sim.py --train` | Pilot-based level training and adaptive radix. |
| `python radix_bridge_sim.py --pack` | Lossless bit ↔ symbol packing capacity. |
| `python radix_bridge_sim.py --photonic` | Multiplication as phase addition + phase-noise table. |

Full flags and sample output: [`docs/CLI_REFERENCE.md`](docs/CLI_REFERENCE.md).

---

## A worked example

`examples/poly.rx` accumulates `acc = acc * x + i` inside a loop. The planner keeps the
accumulator native and leaves the loop counter and comparison in binary:

```text
# domain plan
line   7: acc    -> NATIVE island  (gain 100 vs crossing cost 98)
line   8: i      -> binary         (gain 10 vs crossing cost 190)

# IR (N = native island, B = binary)
L1:
    t1 = B.lt i, 10
    jz t1, L2
    t2 = N.mul acc, x
    t3 = N.add t2, i
    acc = t3
    t4 = B.add i, 1
    i = t4
    jmp L1
L2:
    print acc
```

Measured planner comparison on this repository (model units, not hardware measurements):

| Program | Policy | Native ops | Binary ops | Crossings | Cost | Output |
|---|---|---:|---:|---:|---:|---:|
| `poly.rx` | `binary` | 0 | 41 | 0 | 162 | 7,846,533 |
| `poly.rx` | `native` | 30 | 11 | 11 | 140 | 7,846,533 |
| `poly.rx` | `auto` | 20 | 21 | 10 | **97** | 7,846,533 |
| `hash.rx` | `binary` | 0 | 101 | 0 | 362 | 162,776 |
| `hash.rx` | `auto` | 0 | 101 | 0 | **362** | 162,776 |

The `auto` planner reduces the modelled cost of `poly.rx` by ~40% versus all-binary, while
correctly leaving `hash.rx` binary because `%` is binary-only. All policies produce identical
program output.

> **Sensitivity note:** for `poly.rx`, the planner keeps the accumulator native on a gain of 100
> against a crossing cost of 98 — a 2% margin. That decision depends on the model constants
> (`ENC_COST=3`, `DEC_COST=8`, `MUL_GAIN=9`) and must be calibrated on hardware before it is
> treated as an engineering result.

---

## What is verified

| Evidence | Result | Reproduce |
|---|---|---|
| Correctness suite | **1,106 checks pass** | `python nbx.py selftest` |
| Policy equivalence | `binary`, `native`, `auto` agree on the example programs | `python nbx.py bench examples/*.rx` |
| Planner behaviour | Native accumulator kept; modulo loop correctly stays binary | `python nbx.py ir examples/poly.rx` |
| RRNS single-fault correction | Every injected single-channel fault is corrected | `python nbx.py selftest` |
| Noise sweep | 2 redundant channels: 98.3% correct at 4° phase noise | `python nbx.py sweep examples/hello.rx --carrier photonic --noise 4 --policy native` |
| Adaptive radix | Picks radix 4 at 25 mV / 40 mV drift (trained SER 4.7e-7) | `python radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40` |
| Photonic phase arithmetic | Index-phase multiplication exact for all primes 3–31 | `python radix_bridge_sim.py --photonic` |
| Lossless packing | 12 trits ↔ 19 bits (99.90%); 5 trits carry 7 bits, not 8 | `python radix_bridge_sim.py --pack` |

Detailed tables and interpretation: [`docs/RESULTS.md`](docs/RESULTS.md).

---

## Design principles

1. **Native where it pays, binary where it must.** Comparison, division, modulo, sign, and
   overflow detection are binary-only in NBX; each forces a Radix Bridge crossing.
2. **Carry-free arithmetic on parallel channels.** RNS turns `+` and `*` into independent
   per-modulus operations; there are no carry chains inside a native island.
3. **Convert late, convert rare.** The planner prices crossings instead of converting eagerly.
4. **Redundancy is not a free lunch.** Extra RRNS channels can correct a single fault, but can
   also miscorrect multi-channel faults or overflow. The model reports this instead of hiding it.
5. **Fail loudly, document limits.** Arithmetic output is separated from the NBX report; if
   the VM detects silent corruption it appends a loud marker. Known failure modes are listed
   below rather than smoothed over.

---

## Specification status

| Capability | This snapshot (v0.1.0) | SOP-NB-ARCH-003 v2.1 target |
|---|---|---|
| NBX lexer, parser, planner, IR, VM | Implemented | Same |
| RNS/RRNS + single-fault correction | Implemented | Same |
| Carriers: ideal, voltage, photonic | Implemented | Same |
| Simulator: SER, Gray, training, packing, photonics | Implemented | Same |
| `--retries` / `RRNSFault` (detect-and-retry) | **Not yet** | v0.2 |
| `--ecc`, `--importance` | **Not yet** | v0.2 |
| `chronon-phase` carrier / `--sigma-ps` | **Not yet** | v0.2 |
| Directory-independent self-test, 1,614 checks | **Not yet** | v0.2 |
| Correlated/burst noise, static range analysis | **Not yet** | Open items O-1/O-3 |

This table is kept explicit so that readers can tell which results come from running code and
which are design targets.

---

## Known limits

- **Software model, not hardware.** Noise is per-operation Gaussian restoration. Real carriers
  have correlated drift, crosstalk, and non-Gaussian tails.
- **RRNS can miscorrect.** With two redundant channels, a multi-channel fault can be
  "corrected" into a confident wrong value. The current code reports `detected` counts but still
  returns the decoded value; detect-and-retry is a v0.2 item.
- **Overflow is a design contract.** `range N;` must bound every native value. RNS wraps
  silently, and two-redundant-channel RRNS can turn an overflow into a wrong result. The VM sets
  a `range_fault` flag, but it is a diagnostic, not a proof.
- **Silent-corruption detection uses an oracle.** The VM carries a shadow true value to compare
  printed results. Real hardware does not have that value; it is a testing device.
- **Cost constants are uncalibrated.** `ENC_COST`, `DEC_COST`, and operation gains are relative
  model units. Electro-optic conversion is likely to dominate real energy in photonic systems.
- **Post-ECC 1e-15 cannot be shown by brute-force Monte Carlo.** That needs analytic or
  importance-sampling evidence, which is specified in SOP v2.1 but not yet implemented here.
- **The electrical range is small.** 8-level voltage channels cover roughly ±419 with no room
  for redundancy; 32-level photonic phase channels model a range of ~10^13 for the same
  channel count. This is the strongest argument for photonic carriers in the model.

---

## Repository map

```text
.
├── nbx.py                         # Compiler, planner, IR, VM, RNS/RRNS, carriers
├── radix_bridge_sim.py            # Phase 0 channel simulator
├── examples/
│   ├── hello.rx                   # Single native island
│   ├── poly.rx                    # Loop with native accumulator
│   ├── hash.rx                    # Modulo forces binary execution
│   └── tiny.rx                    # Fits an 8-level voltage carrier
├── docs/
│   ├── SOP-NB-ARCH-003-v2.1.html  # Architecture specification
│   ├── ARCHITECTURE.md            # How the implementation works
│   ├── LANGUAGE.md                # .rx grammar and semantics
│   ├── CLI_REFERENCE.md           # Every command and flag
│   ├── RESULTS.md                 # Reproducible measurements
│   ├── ROADMAP.md                 # Version and phase plan
│   └── FAQ.md                     # Common technical questions
├── .github/                       # CI and contribution templates
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── CHANGELOG.md
├── CITATION.cff
├── requirements.txt
├── LICENSE
└── README.md
```

---

## Documentation

| Document | What it covers |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Pipeline, planner cost model, IR, VM, RNS/RRNS, carriers |
| [Language](docs/LANGUAGE.md) | `.rx` grammar, semantics, operator domains, examples |
| [CLI reference](docs/CLI_REFERENCE.md) | Commands, flags, exit behaviour, sample output |
| [Results](docs/RESULTS.md) | Every measured table, with reproduction commands |
| [Roadmap](docs/ROADMAP.md) | v0.2 gaps, Phase 0–3 plan, open research items |
| [FAQ](docs/FAQ.md) | Is this hardware? Why RNS? Why photonics? 5 trits vs 8 bits? |
| [Specification](docs/SOP-NB-ARCH-003-v2.1.html) | Full SOP-NB-ARCH-003 v2.1 |

---

## Contributing

Issues and pull requests are welcome, especially:

- reproducible counterexamples to a planner or RRNS result;
- calibrated cost constants from real hardware;
- correlated-noise and burst-error models;
- static range/interval analysis for `.rx`;
- independent implementations of the packing and CRT checks.

Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) before opening a PR. By participating you agree
to the [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

---

## Citation

If you use this work in research, cite it using [`CITATION.cff`](CITATION.cff):

```bibtex
@software{belay_radixbridge_2026,
  author  = {Belay, Misgan},
  title   = {RADIXBRIDGE: A Compiler, Virtual Machine, and Channel Simulator for Native-Valued Computing},
  year    = {2026},
  version = {0.1.0},
  license = {MIT},
  url     = {https://github.com/zemen-ethio/RADIXBRIDGE}
}
```

---

## License

Released under the [MIT License](LICENSE). © 2026 Misgan Belay.

## Author

**Misgan Belay** — [github.com/zemen-ethio](https://github.com/zemen-ethio)

*Research prototype. Use the results as model evidence, not as hardware claims.*
