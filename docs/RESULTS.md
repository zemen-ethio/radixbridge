# Results

Every number in this document was produced by the code in this repository. Commands are given
so that results can be regenerated. These are **model results**: relative cost units, an
abstract Gaussian noise model, and no hardware measurements.

**Environment for the recorded run**

| Item | Value |
|---|---|
| Date | 2026-12-03 |
| Python | 3.12.10 |
| NumPy | 2.4.6 |
| Platform | Windows, CPython |
| Code version | 0.1.0 |

Python 3.8+ should reproduce the same arithmetic; NumPy's RNG streams may differ across major
versions, so Monte Carlo counts can vary slightly while analytic values do not.

---

## 1. Correctness suite

```bash
python nbx.py selftest
```

```text
selftest OK (1106 checks): CRT round-trip, RRNS single-fault correction, policy equivalence
```

The 1,106 checks comprise:

- 600 randomized CRT round-trips with 0 and 2 redundant channels;
- 500 injected single-channel faults, each of which must decode as `corrected`;
- 6 policy-equivalence checks over `hello`, `poly`, and `hash`.

This establishes internal consistency. It does not establish that the architecture is
physically realizable.

---

## 2. Planner behaviour

```bash
python nbx.py bench examples/poly.rx
python nbx.py bench examples/hash.rx
python nbx.py bench examples/tiny.rx --carrier voltage --noise 5
```

### 2.1 `poly.rx` — native accumulator

| Policy | Native ops | Binary ops | ENC | DEC | Crossings | Cost | Output |
|---|---:|---:|---:|---:|---:|---:|---:|
| `binary` | 0 | 41 | 0 | 0 | 0 | 162 | 7,846,533 |
| `native` | 30 | 11 | 0 | 11 | 11 | 140 | 7,846,533 |
| `auto` | 20 | 21 | 9 | 1 | 10 | **97** | 7,846,533 |

The `auto` plan is ~40% cheaper than all-binary in model units. It keeps the accumulator native
and pays one decode at `print`, plus encodings for the binary loop counter. Forcing everything
native is worse than `auto` because the binary-only comparison forces repeated conversions.

**Caveat:** the accumulator decision is a 100 vs 98 margin (2%). The result is sensitive to the
cost constants and should not be read as a hardware conclusion.

### 2.2 `hash.rx` — binary-only modulo

| Policy | Native ops | Binary ops | ENC | DEC | Crossings | Cost | Output |
|---|---:|---:|---:|---:|---:|---:|---:|
| `binary` | 0 | 101 | 0 | 0 | 0 | 362 | 162,776 |
| `native` | 20 | 81 | 0 | 20 | 20 | 502 | 162,776 |
| `auto` | 0 | 101 | 0 | 0 | 0 | **362** | 162,776 |

The planner correctly declines to build a native island: `%` is binary-only, so every native
iteration would pay a crossing. This is the "convert rare" rule doing useful work.

### 2.3 `tiny.rx` — voltage carrier

```bash
python nbx.py bench examples/tiny.rx --carrier voltage --noise 5
```

| Policy | Native ops | Binary ops | ENC | DEC | Crossings | Cost | Output |
|---|---:|---:|---:|---:|---:|---:|---:|
| `binary` | 0 | 4 | 0 | 0 | 0 | 24 | 89 |
| `native` | 4 | 0 | 0 | 1 | 1 | **12** | 89 |
| `auto` | 4 | 0 | 0 | 1 | 1 | **12** | 89 |

The range `200` fits an 8-level voltage carrier. No redundancy is requested; with redundancy,
the legitimate range shrinks sharply (see §4.3).

---

## 3. Photonic execution

```bash
python nbx.py run examples/hello.rx --carrier photonic --noise 1 --redundant 2
```

```text
57723

--- NBX report ---
moduli      : legit [7, 8, 11, 13, 15, 17] + redundant [19, 23]  (range +/-1,021,019 ~ 21-bit, 8 parallel channels, max 23 levels)
carrier     : photonic (noise 1.0)
ops         : native 4 (32 channel-ops, zero carry chains) | binary 0
crossings   : ENC 0 + DEC 1 = 1 bridge crossings
cost model  : 12 units (native op 1, binary add 2, binary mul 10, ENC 3, DEC 8 - model units, NOT measurements)
RRNS        : corrected 0 | detected-uncorrectable 0
```

Observations:

- Eight coprime channels cover ±1,021,019 with a ~21-bit equivalent range.
- The native island performs 4 operations as 32 channel operations (4 × 8), with no carry
  chains.
- Only the final `print` crosses back to binary.
- Redundancy is present but no fault occurred at 1° phase noise in this run.

---

## 4. Fault sweeps

```bash
python nbx.py sweep examples/hello.rx --carrier photonic --noise 4 --policy native
```

300 seeded runs per redundancy level:

| Redundant channels | Total channels | Correct runs | Corrected | Detected | Silent wrong |
|---:|---:|---:|---:|---:|---:|
| 0 | 6 | 95.0% | 0 | 0 | 15 |
| 1 | 7 | 90.3% | 0 | 29 | 29 |
| 2 | 8 | **98.3%** | 63 | 4 | 5 |

### Interpretation

- One redundant channel performs **worse** than none (90.3% vs 95.0%) because a detected fault
  is still returned as a decoded value. The decoder detects 29 failures but also produces 29
  silent wrong answers. This is SOP finding F-1.
- Two redundant channels improve correctness to 98.3%, but 5 runs are still silently wrong.
  In-place correction can miscorrect multi-channel faults.
- The right operational fix is **detect-and-retry** (abort and re-execute), not more in-place
  correction. SOP v2.1 design rule DR-1. The current snapshot does not implement retries.

These results should not be quoted as "RRNS gives 98.3% correctness" without the 5 silent
failures. The point is the shape of the trade-off, not a headline number.

---

## 5. Level training and adaptive radix

```bash
python radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40
```

```text
Level Training: sigma=25.0 mV, inner-level drift up to +-40.0 mV, target SER <= 1e-06

  r bits/sym  est. SER (trained)  est. SER (untrained, midpoint)  decision
 16     4.00             3.3e-01                         3.8e-01
  8     3.00             3.8e-02                         5.1e-02
  5     2.32             1.3e-03                         2.2e-03
  4     2.00             4.7e-07                         6.7e-06  <== selected (highest radix meeting target)

Active radix = 4  -> 2.00 bits per symbol
```

Interpretation:

- Without training, radix 4 misses the `1e-6` target (6.7e-6). With pilot-based thresholds it
  passes (4.7e-7), a ~14× SER improvement.
- Radix 5 and above fail the target under this drift, so the selector stops at 4.
- If no radix passed, the selector would fall back to radix 2 (Binary Safe Mode), preserving
  deterministic binary boot.

This is a model of calibration, not a hardware calibration procedure.

---

## 6. Analytic SER vs noise

```bash
python radix_bridge_sim.py --sigma-mv 45
```

| Radix | Bits/symbol | Half-margin | Margin/σ | Raw SER | Verdict (`≤ 1e-6`) |
|---:|---:|---:|---:|---:|---|
| 2 | 1.00 | 400 mV | 8.9 | 3.1e-19 | OK |
| 3 | 1.58 | 200 mV | 4.4 | 5.9e-6 | Needs ECC / lower r |
| 4 | 2.00 | 133 mV | 3.0 | 2.3e-3 | Needs ECC / lower r |
| 5 | 2.32 | 100 mV | 2.2 | 2.1e-2 | Needs ECC / lower r |
| 8 | 3.00 | 57 mV | 1.3 | 1.8e-1 | Needs ECC / lower r |
| 16 | 4.00 | 27 mV | 0.6 | 5.2e-1 | Needs ECC / lower r |

At 45 mV, only radix 2 meets a raw `1e-6` target. Higher radices require coding, calibration,
or lower noise. This is why adaptive radix selection and Binary Safe Mode exist.

---

## 7. Monte Carlo and Gray coding

```bash
python radix_bridge_sim.py --radix 4 --sigma-mv 45 --symbols 20000000
```

```text
radix 4, sigma 45.0 mV, 20,000,000 symbols
  analytic SER : 2.285e-03
  Monte Carlo  : 2.283e-03
  bit error rate  Gray: 1.142e-03   natural binary: 1.524e-03   (Gray advantage 1.33x)
```

- Analytic and Monte Carlo SER agree to ~0.1%.
- Gray labelling reduces bit-error rate by ~1.33× at the same symbol-error rate.
- The tool explicitly notes that Monte Carlo cannot resolve rates below ~`1e-7` at this
  sample size. Post-ECC `1e-15` claims need analytic or importance-sampling evidence, which is
  not implemented in this snapshot.

---

## 8. Lossless packing

```bash
python radix_bridge_sim.py --pack
```

| Radix | Symbols | Bits | Efficiency |
|---:|---:|---:|---:|
| 3 | 7 | 11 | 99.15% |
| 5 | 10 | 23 | 99.06% |
| 6 | 7 | 18 | 99.48% |
| 7 | 5 | 14 | 99.74% |

Corrections and notes printed by the tool:

- 5 base-3 symbols = 243 states → only **7 bits** losslessly (88.3%), not 8.
- 6 base-3 symbols = 729 states → only **9 bits** (94.6%), not 10.
- 3 base-5 symbols = 125 states → only **6 bits** (86.1%), not 7.
- 12 trits ↔ 19 bits is lossless (99.90%), verified on a 19-bit value. The reverse converter is
  a multiply-add unit, not a 256-entry ROM.

This corrects a common claim that 5 trits map to 8 bits. The mapping works in the
native→binary direction only; it is not injective in reverse.

---

## 9. Photonic phase arithmetic and noise

```bash
python radix_bridge_sim.py --photonic
```

Verified: index-phase multiplication is exact for all primes 3, 5, 7, 11, 13, 17, 19, 23, 29,
and 31, for all nonzero pairs. The simulated addition identity is likewise exact by
construction. (An earlier v0.1 build tested only six of these primes; the loop was extended to
cover all ten.)

Per-operation level-slip probability:

| Phase σ | m = 7 | m = 11 | m = 16 | m = 31 |
|---:|---:|---:|---:|---:|
| 0.5° | < 10^-300 | 6.4e-235 | 4.2e-112 | 3.5e-31 |
| 1° | 8.1e-146 | 3.5e-60 | 2.3e-29 | 6.4e-9 |
| 2° | 7.8e-38 | 2.8e-16 | 1.9e-8 | 3.7e-3 |
| 4° | 1.3e-10 | 4.3e-5 | 4.9e-3 | 1.5e-1 |

Interpretation:

- Smaller moduli have wider phase margins and are dramatically more robust.
- A 31-level channel is unusable at 2° and 4° phase noise, while a 7-level channel remains
  essentially error-free.
- The compiler trades channel count against margin (`choose_moduli`), which is why modulus
  selection is part of the architecture rather than an implementation detail.

---

## 10. Range arithmetic for carriers

The maximum legitimate cover for a carrier is bounded by the product of the largest coprime
moduli it can represent:

| Carrier | Max level | Maximum legitimate product (model) | Approx. signed range |
|---|---:|---:|---:|
| `voltage` | 8 | 3 × 5 × 7 × 8 = 840 | ±419 |
| `photonic` | 32 | 32 × 27 × 25 × 7 × 11 × 13 × 17 × 19 × 23 × 29 × 31 ≈ 1.44e14 | ≈ ±7.2e13 |

The voltage range leaves almost no room for redundant channels above the legitimate moduli. The
photonic range leaves substantial room, which is the model's main argument for a photonic
native carrier. This is a counting argument, not a link-budget analysis.

---

## 11. What these results do not show

- That any of this is faster, smaller, or more energy-efficient than binary hardware.
- That the noise model matches a real photonic or electrical channel.
- That the cost constants reflect real conversion costs.
- That RRNS correction is reliable under correlated or burst noise.
- That post-ECC `1e-15` is achievable; no ECC or importance-sampling code exists here.
- That the planner's close decisions are robust.

The strongest defensible claims are:

1. The compiler, IR, VM, and RRNS logic are internally consistent and pass 1,106 checks.
2. The planner exhibits the intended Convert-Late, Convert-Rare behaviour on the examples.
3. RRNS in-place correction has a real multi-fault miscorrection hazard that must be handled
   with detect-and-retry or stronger coding.
4. Lossless packing arithmetic rules out 5-trit↔8-bit as a bidirectional map.
5. Photonic phase margins favour small moduli, creating a real channels-vs-margin trade-off.

---

## 12. Reproduce everything

```bash
python nbx.py selftest
python nbx.py ir    examples/poly.rx
python nbx.py bench examples/poly.rx
python nbx.py bench examples/hash.rx
python nbx.py bench examples/tiny.rx --carrier voltage --noise 5
python nbx.py run   examples/hello.rx --carrier photonic --noise 1 --redundant 2
python nbx.py sweep examples/hello.rx --carrier photonic --noise 4 --policy native
python radix_bridge_sim.py --sigma-mv 45
python radix_bridge_sim.py --radix 4 --sigma-mv 45 --symbols 20000000
python radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40
python radix_bridge_sim.py --pack
python radix_bridge_sim.py --photonic
```

Monte Carlo counts can vary with the NumPy RNG implementation; analytic values and planner
statistics are deterministic.
