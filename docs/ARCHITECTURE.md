# Architecture

This document describes how the RADIXBRIDGE reference toolchain works: the compiler pipeline,
the cost-model planner, the intermediate representation, the virtual machine, the residue
arithmetic, and the physical carrier models.

It documents the code in this repository (v0.1.0). Where the code differs from
[SOP-NB-ARCH-003 v2.1](SOP-NB-ARCH-003-v2.1.html), the difference is called out explicitly.

---

## 1. Scope

### In scope

- A small imperative language (`.rx`) with signed integer arithmetic and control flow.
- A domain planner that assigns each arithmetic operation to a **native** (`N`) residue
  island or to **binary** (`B`) execution.
- A three-address IR and a virtual machine with lazy Radix Bridge crossings.
- Redundant residue number system (RRNS) arithmetic with CRT reconstruction and single-fault
  correction.
- Abstract carriers: `ideal`, `voltage`, and `photonic`.
- A Phase 0 simulator for symbol-error rate, Gray coding, level training, packing, and
  photonic phase arithmetic.

### Out of scope

- Silicon, photonic, or mixed-signal implementation.
- Calibrated energy, latency, or area numbers.
- A production compiler, optimizer, or operating-system integration.
- Post-ECC analysis (`--ecc`), importance sampling (`--importance`), and the `chronon-phase`
  carrier. These appear in SOP v2.1 as v0.2 work.

**All numeric results are model results.** Cost units are relative model units, and the noise
model is an abstraction.

---

## 2. System context

SOP-NB-ARCH-003 defines layers N0–N3 (native), N2.5 (the Radix Bridge), and B2–B9 (binary
compatibility). The reference toolchain models the software-visible parts of that stack:

| SOP layer | Model in this repository |
|---|---|
| N0 — energetic substrate | Not modelled; implicit in the carrier abstraction |
| N1 — multi-energetic symbol bus | `Carrier` (restoration noise per operation) |
| N2 — native compute islands | `RNS` / `RRNS`, carry-free `+`, `-`, `*` |
| N2.5 — Radix Bridge Unit | `ENC` / `DEC` crossings in the VM, priced by the planner |
| N3 — native memory | Not modelled |
| B2–B9 — binary compatibility | Python integers and the VM's binary domain |
| Level Training / Adaptive Radix | `radix_bridge_sim.py --train` |
| Binary Safe Mode | Radix 2 fallback in training |

The implementation does not claim to model the analog front end, the optical link budget, or
the energy of electro-optic conversion.

---

## 3. End-to-end pipeline

```text
source (.rx)
    │
    ▼
lexer ──────────────► tokens
    │
    ▼
recursive-descent parser
    │
    ▼
AST
    │
    ▼
cost-model domain planner ──► domain plan (N / B per assignment)
    │
    ▼
IR generator ──────────────► three-address IR tagged N or B
    │
    ▼
virtual machine ───────────► values + report
    │
    └── lazy ENC / DEC crossings at the bridge
```

The pipeline is deliberately small and deterministic. There is no separate optimizer pass and
no register allocator; temporaries are Python objects indexed by number.

### 3.1 Front end

- `lex()` uses one regular expression to produce `num`, `id`, `kw`, `op`, and `eof` tokens.
- `Parser` is a hand-written recursive-descent parser. It builds tuple-based AST nodes.
- Comments start with `#` and run to end of line.
- The grammar is documented in [LANGUAGE.md](LANGUAGE.md).

The parser's expression grammar enforces precedence:

```text
expression := add [ comparison add ]
add        := mul { ("+" | "-") mul }
mul        := unary { ("*" | "/" | "%") unary }
unary      := "-" unary | atom
atom       := number | identifier | "(" expression ")"
```

Comparisons are non-associative: `a < b < c` is a syntax error rather than a chained
comparison.

### 3.2 Flattening and loop depth

`flatten()` converts nested statements into a flat list while recording:

- a unique statement id;
- the loop `depth` (nested `while` increments it);
- whether the statement is inside a `native { ... }` block (`forced`).

Loop depth matters because the planner weights operations by `10^depth`. The intent is that an
operation executed repeatedly inside a loop should dominate a one-off crossing at the boundary.

### 3.3 AST expression forms

| Form | Meaning |
|---|---|
| `("num", n)` | Integer literal |
| `("var", name)` | Variable reference |
| `("neg", e)` | Arithmetic negation |
| `("bin", op, lhs, rhs)` | Binary operator |

---

## 4. The domain planner

The planner answers one question per assignment:

> Is the modelled saving from executing this arithmetic natively greater than the modelled cost
> of the crossings it requires?

### 4.1 Eligibility

An expression is **native-eligible** only if every arithmetic operator is one of `+`, `-`, `*`
or unary negation, applied to eligible subexpressions. Literals and variables are eligible.

The following operators are **binary-only** and force a crossing if a native value is used:

```text
/   %   ==   !=   <   >   <=   >=
```

This is not an implementation shortcut: RNS is weak at comparison, division, sign, and overflow
detection. The planner reflects that hardware reality.

### 4.2 Policies

| Policy | Behaviour |
|---|---|
| `binary` | All arithmetic in the binary domain. |
| `native` | All eligible arithmetic in the native domain; binary-only operators still cross. |
| `auto` | Use the cost model described below. |

`native { ... }` blocks force native execution and reject any binary-only operator inside the
block at compile time.

### 4.3 Cost model

Constants are defined at the top of `nbx.py`:

```python
ENC_COST, DEC_COST, MUL_GAIN, ADD_GAIN = 3, 8, 9, 1
```

The model prices operations as follows:

| Event | Cost |
|---|---:|
| Native operation | 1 |
| Binary add / comparison / control | 2 |
| Binary multiply | 10 |
| `ENC` (binary → native) | 3 |
| `DEC` (native → binary) | 8 |

For an assignment at loop depth `d`, with `ops` arithmetic operations of which `muls` are
multiplications:

```text
f     = 10^d
gain  = f * (muls * MUL_GAIN + (ops - muls) * ADD_GAIN)
enc   = number of variables read whose current domain is not native
duse  = sum of 10^reader_depth over binary-context readers of the assigned variable
pen   = f * ENC_COST * enc + DEC_COST * duse

choose NATIVE if gain > pen, otherwise BINARY
```

`duse` penalises producing a native value that binary code will immediately need to decode. It
is the "convert rare" half of *Convert-Late, Convert-Rare*.

### 4.4 Fixpoint iteration

Variable domains depend on each other, so the planner iterates:

1. Seed each assignment with an optimistic domain (`N` when eligible, unless policy is
   `binary`).
2. Recompute each assignment's domain using the current variable-domain map.
3. Recompute the map `res[var]`, which is `N` only if **every** assignment to that variable is
   native.
4. Stop when the assignment-domain map stops changing, or after 8 iterations.

The iteration bound is a safety valve. It is deterministic and sufficient for the example
programs, but it is not a general dataflow solver.

### 4.5 Explanation output

`compile_src()` returns a human-readable report. Each line states the chosen domain and the
reason, for example:

```text
line   7: acc    -> NATIVE island  (gain 100 vs crossing cost 98)
line   8: i      -> binary         (gain 10 vs crossing cost 190)
```

When the decision is close, the report exposes the margin. That is intentional: it lets a
reader challenge the constants rather than treating the plan as ground truth.

### 4.6 Known limitation: constant sensitivity

For `examples/poly.rx`, the accumulator is native on a margin of 100 vs 98 (2%). Changing
`ENC_COST`, `DEC_COST`, or the gain constants can flip the decision. The constants are relative
model units, not measurements. See SOP v2.1 §6.3 and design rule DR-7.

---

## 5. Intermediate representation

The IR is a list of tuples. Every arithmetic instruction carries a domain tag:

```text
(op, destination, operand_a, operand_b, domain)
```

| Opcode | Meaning | Domain |
|---|---|---|
| `add`, `sub`, `mul` | Arithmetic | `N` or `B` |
| `div`, `mod` | Truncating division / remainder | `B` |
| `eq`, `ne`, `lt`, `gt`, `le`, `ge` | Comparison (result 0/1) | `B` |
| `neg` | Negation | `N` or `B` |
| `mov` | Variable assignment | `B` (tag is bookkeeping) |
| `print` | Convert to binary and print | `B` |
| `jz` | Jump if zero | `B` |
| `jmp` | Unconditional jump | `B` |
| `label` | Jump target | — |

A listing marks domains explicitly:

```text
t2 = N.mul acc, x
t3 = N.add t2, i
t4 = B.add i, 1
```

`N` operations consume and produce residue vectors. `B` operations consume and produce Python
integers. The VM inserts conversions lazily, not at IR generation time.

---

## 6. Virtual machine

### 6.1 Register representation

Each VM register is a `Reg` with three fields:

| Field | Meaning |
|---|---|
| `b` | Binary value, or `None` if not materialised |
| `r` | Residue vector, or `None` if not materialised |
| `t` | Shadow "true" value used for testing |

The shadow value is an **oracle**. It lets the VM detect silent corruption when a printed value
differs from the mathematically correct result. Real hardware does not have this value; it is a
verification device, and the documentation says so.

### 6.2 Lazy crossings

- `get_b(reg)` triggers a **DEC** crossing if `b` is `None`: decode the residue vector through
  CRT, increment `DEC`, and add `DEC_COST`.
- `get_r(reg)` triggers an **ENC** crossing if `r` is `None`: encode the binary value, pass it
  through the carrier's restoration model, increment `ENC`, and add `ENC_COST`.

Constants are exact: `Reg(value, enc(value), value)`. A literal is assumed to be a perfect
phase/level preset, so it does not pay an encoding cost.

This laziness is the software expression of *Convert-Late*: a value keeps whichever
representations it already has, and conversion happens only when an operation demands it.

### 6.3 Execution

The VM is a simple switch loop with a step limit of 5,000,000 to catch runaway programs.

For a native operation:

1. Ask for residue vectors from both operands (possibly triggering `ENC`).
2. Apply the per-modulus operation: `(a ± b) mod m` or `(a * b) mod m`.
3. Pass the result through `Carrier.restore()`.
4. Compute the true result from the shadow values for diagnostics.
5. Set `range_fault` if `|true| > RNS.V`.

For a binary operation, both operands are materialised as binary values and the operation is
executed directly.

### 6.4 Error and diagnostic paths

| Condition | Behaviour |
|---|---|
| Undefined variable | `NameError` |
| Division by zero | `ZeroDivisionError` |
| Step limit exceeded | `RuntimeError` |
| Native value outside declared range | `range_fault` flag in the report |
| Printed value differs from shadow value | `silent_corruption` counter + loud marker in output |
| RRNS decode status | `ok`, `corrected`, or `detected` counters |

The current snapshot does **not** implement detect-and-retry. A `detected` RRNS result is
counted and reported, but the decoded value is still returned. This is a known high-severity
gap (SOP finding F-1), fixed by the planned `--retries` mechanism in v0.2.

---

## 7. Residue arithmetic

### 7.1 RNS basics

Given pairwise-coprime moduli `m_1, …, m_k`, a value `v` is represented by:

```text
r_i = v mod m_i
```

The legitimate product is:

```text
M_L = ∏ m_i
```

The signed range is symmetric:

```text
V = (M_L - 1) // 2
v ∈ [-V, V]
```

Encoding and decoding are O(k) (encode) and O(k) modular inverses (CRT decode). Addition,
subtraction, and multiplication are independent per channel and carry-free.

### 7.2 CRT reconstruction

For a complete residue set:

```text
M_i = M / m_i
x   = Σ r_i * M_i * (M_i^{-1} mod m_i)   (mod M)
```

Signed interpretation maps `x > V` to `x - M`.

### 7.3 Redundant channels and single-fault correction

Two redundant moduli are added above the largest legitimate modulus. The total product is:

```text
M_T = M_L * M_R
```

Decoding proceeds as follows:

1. Reconstruct `x` over all channels.
2. If `x` lies in the legitimate signed window, accept it as `ok`.
3. Otherwise, for each channel `i`, reconstruct while skipping `i`.
4. Collect candidates that lie in the legitimate window.
5. If exactly one candidate exists, return it as `corrected`.
6. Otherwise return `detected`.

The logic relies on the fact that a single faulty channel produces an inconsistent full
reconstruction, while skipping the faulty channel restores consistency. Redundant moduli must
exceed every legitimate modulus so the legitimate and redundant ranges do not overlap.

### 7.4 Why RRNS is not a free lunch

- A **single** channel fault is correctable with two redundant channels.
- A **multi-channel** fault can produce multiple legitimate-looking candidates or a single
  wrong candidate. The decoder reports `detected` when it cannot decide, but it cannot detect
  every mis-correction.
- An **overflow** outside the legitimate range is indistinguishable from a fault in some
  cases. With two redundant channels, the decoder can "correct" an overflow into a wrong value.
- Adding channels costs area, energy, and modulus headroom.

These are not hidden: they drive the fault sweep, the design rules in SOP v2.1, and the
roadmap item for static range analysis.

### 7.5 Modulus selection

`choose_moduli(bound, max_level, redundant=0, prefer="margin")` searches for a set of
pairwise-coprime moduli whose product covers `2*bound + 1`.

Two strategies exist:

| Strategy | Caps | Effect |
|---|---|---|
| `margin` (default) | Ascending from 2 to `max_level` | Many small moduli → wider per-channel noise margin, more channels |
| `channels` | Descending from `max_level` | Fewer, larger moduli → fewer channels, narrower margin |

The search (`_search`) minimises the product and then the sum of moduli for a fixed channel
count, and prunes branches that cannot reach the required product. Redundant moduli are chosen
above the largest legitimate modulus, pairwise-coprime with everything already selected.

If the range cannot fit the carrier, the function raises `SystemExit` with an estimate of the
maximum cover. The estimate uses the product of the largest prime power of each prime up to
`max_level`; it is a diagnostic bound, not a proof of optimality.

Consequences visible in the examples:

| Carrier | Levels | Typical cover | Consequence |
|---|---:|---|---|
| `voltage` | 8 | ~±419 | Almost no room for redundancy |
| `photonic` | 32 | ~±10^13 | Room for several channels and redundancy |
| `ideal` | 32 | ~±10^13 | Noise-free reference |

The voltage limit is one of the strongest arguments for photonic carriers in the model.

---

## 8. Physical carrier models

`Carrier` models **per-operation restoration noise** for one residue channel. It is not a
physical-layer simulation.

| Kind | Levels | Noise interpretation | Restoration |
|---|---:|---|---|
| `ideal` | 32 | None | Identity |
| `voltage` | 8 | `--noise` is σ in mV | Gaussian, rounded, clamped to `[0, m-1]` |
| `photonic` | 32 | `--noise` is phase σ in degrees | Gaussian, rounded modulo `m` |

### 8.1 Voltage

Level spacing is `VDD / (m - 1)` with `VDD = 0.8 V`. A noise of `σ_mV` becomes:

```text
σ_level = (σ_mV / 1000) / (VDD / (m - 1))
```

Rounding then clamping models saturation at the supply rails. Clamping is why voltage noise
behaves differently from phase noise at the extremes.

### 8.2 Photonic

A residue `k mod m` is modelled as a phase `2πk/m`. A phase noise of `σ_deg` becomes:

```text
σ_level = σ_deg * m / 360
```

The result wraps modulo `m`, because phase is already modulo `2π`. There is no clamping.

### 8.3 What is not modelled

- Correlated drift across channels or operations.
- Crosstalk, dispersion, detector nonlinearity, or thermal transients.
- Burst errors.
- Energy or latency of modulation, demodulation, or electro-optic conversion.
- Calibration error, apart from the explicit level-training model.

The Gaussian, independent, per-operation model is a deliberate first-order abstraction.

---

## 9. Phase 0 simulator

`radix_bridge_sim.py` provides four independent experiments.

### 9.1 Analytic SER table

For radix `r`, level spacing `VDD/(r-1)`, and half-margin `h = VDD/(2(r-1))`:

```text
P_symbol_error = 2 * (r - 1) / r * Q(h / σ)
Q(x) = 0.5 * erfc(x / sqrt(2))
```

This treats each symbol as equally likely and only its two nearest neighbours as error
boundaries. It is an analytic first-order model.

### 9.2 Monte Carlo

`--radix R` transmits uniformly random symbols, adds Gaussian noise, quantises with midpoint
thresholds, and counts symbol errors. For power-of-two radices it also computes bit-error rate
under Gray and natural binary labelling.

Monte Carlo cannot resolve rates far below `1/N`. The tool prints that limitation rather than
pretending an observed zero means zero.

### 9.3 Level Training and Adaptive Radix

`--train` models an unknown per-level drift with outer levels anchored to 0 V and VDD:

1. For each candidate radix from 16 down to 2, apply random inner-level drift.
2. Estimate each level from a pilot sweep (default 4,000 samples per level).
3. Place thresholds at midpoints between measured levels.
4. Estimate SER from the measured levels and the noise σ.
5. Select the highest radix meeting the target SER (default `1e-6`).
6. If none do, select radix 2 — **Binary Safe Mode**.

This is a model of a calibration loop, not a hardware calibration procedure. It demonstrates
the policy: prefer the highest radix that survives measured noise and drift, and fall back to
binary deterministically.

### 9.4 Lossless packing

Binary-to-native conversion must be injective in both directions. `m` bits fit in `k` symbols
of radix `r` if and only if:

```text
2^m ≤ r^k
```

The achievable efficiency is `m / (k log2 r)`. The tool reports record-setting packings and
corrects a common error: 5 trits (243 states) carry only **7** bits losslessly, not 8. 12 trits
(531,441 states) carry 19 bits (524,288 states) at 99.90% efficiency, but the reverse converter
is a multiply-add unit, not a 256-entry ROM.

### 9.5 Photonic arithmetic

The simulator verifies two phase-domain identities for prime moduli:

- **Addition:** add phases; wrap-around modulo `m` is automatic.
- **Multiplication:** add discrete-log phases, `a*b = g^(log_g a + log_g b)`, where `g` is a
  primitive root modulo `p`.

It checks all nonzero pairs for primes 3, 5, 7, 11, 13, 17, 19, 23, 29, and 31, then prints a
level-slip table using:

```text
P_slip = erfc( (π/m) / (σ_phase * sqrt(2)) )
```

with a half-level margin of `π/m`.

---

## 10. Design decisions and consequences

| Decision | Why | Consequence |
|---|---|---|
| Python arbitrary-precision integers | Focus on architecture, not fixed-width emulation | Overflow is only modelled through `range N;` and `range_fault` |
| Tuple AST and IR | Small, inspectable, dependency-free | Less ergonomic than a real compiler IR |
| Recursive-descent parser | Easy to audit | No error recovery; first syntax error aborts |
| Domain planner as a fixpoint over assignments | Captures variable-level domain consistency | Bounded to 8 iterations; not a full dataflow analysis |
| Lazy conversions | Implements Convert-Late directly | Stats depend on execution path, not static count |
| Shadow true value | Enables silent-corruption detection | Not available on real hardware |
| Relative cost constants | Makes trade-offs visible | Decisions near the margin are not trustworthy |
| Gaussian independent noise | Simple, reproducible baseline | Understates correlated/burst failures |
| Explicit `range N;` | RNS needs a declared window | User must bound values; overflow can alias |

---

## 11. Extension points

The code is intentionally small enough to extend:

- **New carrier:** add an entry to `Carrier.LEVELS` and a branch in `Carrier.restore()`.
- **New planner constant or operation class:** update the constants and `eligible()` /
  `count_ops()`.
- **New IR opcode:** add it to `OPN`, `Gen`, `listing()`, and the VM dispatch.
- **New simulator experiment:** add an argparse flag and a function, keeping the existing
  modes independent.
- **New RRNS policy:** extend `RNS.decode()`; keep the `ok` / `corrected` / `detected`
  contract stable so tests and reports remain comparable.

When changing arithmetic, run `python nbx.py selftest` and compare all three policies. When
changing noise or modulus selection, regenerate [RESULTS.md](RESULTS.md) rather than editing
numbers by hand.

---

## 12. References

- Szabo, N. S., & Tanaka, R. I. (1967). *Residue Arithmetic and Its Applications to Computer
  Technology*. McGraw-Hill.
- Watson, R. W., & Hastings, C. W. (1966). Self-checked computation using residue arithmetic.
  *Proceedings of the IEEE*.
- Garner, H. L. (1959). The residue number system. *IRE-AIEE Western Joint Computer Conference*.
- SOP-NB-ARCH-003 v2.1, included at
  [`docs/SOP-NB-ARCH-003-v2.1.html`](SOP-NB-ARCH-003-v2.1.html).

The references provide background for RNS and RRNS. They do not validate this repository's
specific cost model or noise assumptions.
