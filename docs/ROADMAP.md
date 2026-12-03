# Roadmap

This roadmap separates what the repository **does today** from what the specification and audit
say should come next. Items are not promises; they are ordered by what most improves the
credibility of the results.

**Current release:** `0.1.0` — the v0.1 reference toolchain described in
[SOP-NB-ARCH-003 v2.1](SOP-NB-ARCH-003-v2.1.html).

> The SOP labels its companion code "RADIXBRIDGE v0.2". This repository is the v0.1 snapshot;
> the v0.2 changes below are **not implemented here**. The distinction is kept explicit so
> readers do not attribute v0.2 results to this code.

---

## Status legend

| Status | Meaning |
|---|---|
| Shipped | Implemented and covered by the self-test |
| Next | Planned for the next code release |
| Research | Needs a model or experiment before implementation |
| Proposal | Design idea; no code yet |

---

## 1. Shipped in 0.1.0

| Capability | Evidence |
|---|---|
| `.rx` lexer, recursive-descent parser, AST | `python nbx.py ir examples/poly.rx` |
| Cost-model domain planner (`auto`, `binary`, `native`) | `python nbx.py bench examples/poly.rx` |
| Three-address IR with `N` / `B` tags | `nbx.py ir` |
| VM with lazy `ENC` / `DEC` crossings | `nbx.py run` |
| RNS / RRNS, CRT, single-fault correction | `python nbx.py selftest` |
| Carriers: `ideal`, `voltage`, `photonic` | `--carrier` |
| Fault sweeps | `nbx.py sweep` |
| Analytic SER, Monte Carlo, Gray coding | `radix_bridge_sim.py` |
| Level Training, Adaptive Radix, Binary Safe Mode | `--train` |
| Lossless packing analysis | `--pack` |
| Photonic phase arithmetic | `--photonic` |
| 1,106-check self-test | `nbx.py selftest` |

---

## 2. Next: 0.2.0 specification parity

These items come from the v2.1 audit findings (F-1 to F-10) and are the highest-value work.

### 2.1 Detect-and-retry (F-1, DR-1)

**Problem.** A detected RRNS fault is still returned as a value. One redundant channel can be
worse than none: at 4° phase noise, 90.3% correct vs 95.0%.

**Plan.**

- Add `--retries N` to `run` and `sweep`.
- On a `detected` or `corrected` result, re-execute the affected native operation or the whole
  program up to `N` times.
- Raise a loud `RRNSFault` after persistent failure.
- Keep silent corruption at zero in the sweep table.

**Exit criterion.** At 4° and 6° phase noise, detect-and-retry with one redundant channel
reaches ≥98% correct runs with zero silent wrong answers.

### 2.2 Range safety (F-2, F-8, DR-6)

**Problem.** RNS wraps silently. With two redundant channels, an overflow can be
"corrected" into a wrong value in a substantial fraction of cases.

**Plan.**

- Flag literals larger than the declared `range`.
- Add interval/static range analysis to the planner (O-1) so overflow is prevented, not just
  detected.
- Emit a compile-time error when a native expression cannot be bounded.
- Document that two redundant channels are not an overflow detector.

**Exit criterion.** No program in the test suite can overflow a native island without a
compile-time diagnostic.

### 2.3 Directory-independent self-test (F-3)

**Problem.** `nbx.py selftest` opens `examples/*.rx` relative to the current directory.

**Plan.** Resolve paths from `Path(__file__).parent`. Add tests that run from a temporary
directory.

**Exit criterion.** `python /path/to/nbx.py selftest` passes from any working directory.

### 2.4 Exhaustive packing verification (F-4)

**Problem.** The 19-bit / 12-trit efficiency is quoted as 99.90%, but the current `--pack`
verifies one example value rather than the whole space.

**Plan.** Verify all `2^19 = 524,288` words for the 12-trit mapping. Report timing and memory.

**Exit criterion.** Exhaustive check passes, or a named counterexample is documented.

### 2.5 Chronon-phase carrier (F-5)

**Problem.** SOP-003 specifies `--carrier chronon-phase --sigma-ps`, but the simulator rejects
both.

**Plan.**

- Add a time-domain carrier model with jitter in picoseconds.
- Add `--carrier {voltage,photonic,chronon-phase}` to the simulator.
- Add `--sigma-ps`.
- Keep the existing default table backward compatible.

**Exit criterion.** The SOP command runs and produces the documented analytic SER.

### 2.6 Post-ECC evidence (F-6, DR-5)

**Problem.** A post-ECC `1e-15` target cannot be demonstrated by brute-force Monte Carlo. It
would need ~`1e15`–`1e16` symbols.

**Plan.**

- `--ecc n,t`: exact block-failure probability in log space for a Reed–Solomon-style model.
- `--importance`: importance-sampling cross-check of the analytic tail.
- Report both raw SER and net bits per symbol after coding overhead (F-7).

**Exit criterion.** For at least one carrier/radix point, analytic and importance-sampled
post-ECC estimates agree within their stated confidence interval.

### 2.7 Output and diagnostic separation (F-9, F-10)

**Problem.** A silent-corruption note is appended to program output, and the VM relies on a
shadow true value that hardware does not have.

**Plan.**

- Keep program output pure values; put every diagnostic in the report.
- Document the oracle explicitly in CLI help and the architecture guide.
- Add a `--strict` mode that fails on any diagnostic.

### 2.8 Self-test growth to 1,614 checks

Add differential fuzzing (1,500 random programs under all three policies), edge cases, and the
new retry/ECC tests described above. Keep the existing checks.

---

## 3. Research items

| ID | Item | Why it matters | Status |
|---|---|---|---|
| O-1 | Compiler static range/interval analysis | Makes overflow impossible rather than detectable | Next |
| O-2 | Closed-loop moduli selection from measured per-channel noise | Connects Level Training to the compiler; self-healing modulus set | Research |
| O-3 | Correlated and burst noise model | Tests the independence assumption behind every error-rate figure | Research |
| O-4 | Time-domain residue prototype in plain CMOS (ring-oscillator/delay-line phase) | Most buildable path; no photonics required | Proposal |
| O-5 | Phase 1 hardware files (`nb_multi_energy_quantizer.cir`, `rbu_core.v`, `rbu_async_fifo.v`, `rbu_tb.v`) | The commands in SOP §5 reference files that do not exist | Proposal |
| O-6 | Falsification tests for Class IV energies | Each speculative energy claim needs an experiment that could prove it wrong | Proposal |
| O-7 | Browser playground for NBX | Lets readers explore the planner and fault sweeps without installing Python | Optional |

Research items are not scheduled. They require a model, a measurement plan, or both.

---

## 4. Phase plan

The phases follow SOP-NB-ARCH-003 §5. This repository is a **Phase 0** artifact.

### Phase 0 — Multi-physics simulation (current)

- Python Monte Carlo channel models for electrical and optical carriers.
- Radix Bridge software model with lazy crossings.
- Analytic and simulated SER; level training; packing; photonic phase arithmetic.
- **Exit criterion:** post-ECC block-failure probability ≤ `1e-15` shown analytically and
  confirmed by importance sampling, plus a verified Gray-coded asynchronous FIFO model.
- **Gap:** ECC and importance sampling are not implemented yet. This phase is not complete.

### Phase 1 — Hybrid FPGA lab

- Zynq or Red Pitaya 14-bit ADC/DAC board plus an optical transceiver emulating N1 and the RBU.
- Unmodified Linux kernel boots across the bridge.
- Live adaptive radix switching under injected noise.
- **Exit criterion:** deterministic boot and correct data transfer under specified noise.

### Phase 2 — Mixed-signal silicon

- 130 nm / 65 nm MPW test chip with a TDC time quantizer, flash ADC ladder, and pilot-symbol
  calibrator.
- **Exit criterion:** eye margin > 7σ across −20 °C to 100 °C.

### Phase 3 — PCIe/CXL accelerator

- Production native-island card (RNS plus optical/RRAM) with a hardware RBU and
  `radixbridge.ko`.
- **Exit criterion:** demonstrated energy-per-operation and bandwidth advantage over a pure
  binary baseline for a named workload.

No Phase 1–3 hardware exists in this repository.

---

## 5. Non-goals

- Replacing binary computing in general-purpose systems.
- Claiming a speed or energy advantage without hardware measurements.
- Supporting vacuum/Casimir, morphic-resonance, or entropic-gradient computing in code.
- A production compiler with full language features.
- Numerical relativity, quantum circuit simulation, or qudit modular adders. These appear in
  the idea vault as analogies, not as implemented claims.

---

## 6. How priorities are chosen

1. **Correctness before performance.** A loud failure is better than a silent wrong answer.
2. **Evidence before claims.** A result is only as good as the command that reproduces it.
3. **Measured constants before planner trust.** Calibrate `ENC_COST`, `DEC_COST`, and gains
   before treating a close planner decision as meaningful.
4. **Small, auditable code before features.** The toolchain should stay readable enough to
   challenge.

---

## 7. Contributing to the roadmap

Open an issue with:

- the item ID (for example `O-3`) or a concrete failure case;
- the command that demonstrates it;
- the expected and observed results;
- whether you are proposing a model, a test, or an implementation.

See [CONTRIBUTING.md](../CONTRIBUTING.md).
