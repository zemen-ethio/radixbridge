# CLI reference

Two executables are provided. Neither installs a package; run them from the repository root.

```text
python nbx.py <command> [file] [options]
python radix_bridge_sim.py [mode] [options]
```

On Windows use `python`. On Unix-like systems `python3` works. NumPy is required only by
`radix_bridge_sim.py`.

---

## 1. `nbx.py`

### 1.1 Synopsis

```text
python nbx.py {run,ir,bench,sweep,selftest} [FILE] [options]
```

| Command | File required | What it does |
|---|:---:|---|
| `selftest` | No | Runs 1,106 built-in correctness checks |
| `ir` | Yes | Prints the domain plan and the generated IR |
| `bench` | Yes | Compares `binary`, `native`, and `auto` policies |
| `run` | Yes | Executes the program and prints the NBX report |
| `sweep` | Yes | Repeats noisy runs across redundancy settings |

### 1.2 Options

| Option | Values | Default | Meaning |
|---|---|---|---|
| `--policy` | `auto`, `binary`, `native` | `auto` | Domain assignment policy |
| `--carrier` | `ideal`, `voltage`, `photonic` | `ideal` | Physical carrier model |
| `--noise` | float | `0.0` | Voltage: σ in mV. Photonic: phase σ in degrees |
| `--redundant` | integer | `0` | Extra RRNS channels (`2` = single-fault correction) |
| `--range` | integer | program's `range`, else `10^6` | Override the native range bound |
| `--seed` | integer | `1` | Seed for the carrier's Gaussian noise |

Options that do not apply to a command are accepted and ignored.

### 1.3 `selftest`

```bash
python nbx.py selftest
```

Output:

```text
selftest OK (1106 checks): CRT round-trip, RRNS single-fault correction, policy equivalence
```

The suite covers:

- CRT encode/decode round-trips with and without redundant channels;
- every single-channel fault must decode as `corrected`;
- `hello`, `poly`, and `hash` must produce identical output under `binary` and `native`
  policies.

It reads `examples/*.rx` relative to the current directory, so run it from the repository root.

### 1.4 `ir`

```bash
python nbx.py ir examples/poly.rx
```

Prints the domain plan with reasons, then the IR listing. Native instructions appear as
`N.mul`, `N.add`, and so on; binary instructions as `B.add`, `B.lt`, and so on.

Useful options: `--policy binary` shows what the program looks like with no native islands.

### 1.5 `bench`

```bash
python nbx.py bench examples/poly.rx
```

Runs the same program under `binary`, `native`, and `auto`, and prints:

```text
policy   native ops binary ops    ENC    DEC crossings    cost   output
binary            0         41      0      0         0     162   7846533
native           30         11      0     11        11     140   7846533
auto             20         21      9      1        10      97   7846533
```

`cost` is in model units. `output` is the last printed value. The benchmark does not verify
that all policies agree; use `selftest` for that.

Options such as `--carrier`, `--noise`, `--redundant`, `--range`, and `--seed` are forwarded to
execution.

### 1.6 `run`

```bash
python nbx.py run examples/hello.rx --carrier photonic --noise 1 --redundant 2
```

Prints program values first, then a report:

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

Report fields:

| Field | Meaning |
|---|---|
| `moduli` | Chosen legitimate and redundant moduli, covered range, channel count |
| `carrier` | Carrier kind and noise setting |
| `ops` | Native operations and equivalent channel operations; binary operations |
| `crossings` | Number of `ENC` and `DEC` conversions |
| `cost model` | Accumulated relative cost |
| `RRNS` | Corrected and detected-uncorrectable counts, when redundancy is enabled |
| `WARNING` | A native value exceeded the declared range |
| `CORRUPTION` | A printed value differed from the shadow true value |

If the requested range does not fit the carrier, the program exits with a message such as:

```text
range ±1000000 with 2 redundant channel(s) does not fit a 8-level carrier
```

Lower `range N;`, reduce `--redundant`, or use a carrier with more levels.

### 1.7 `sweep`

```bash
python nbx.py sweep examples/hello.rx --carrier photonic --noise 4 --policy native
```

Runs 300 seeded trials for `--redundant 0`, `1`, and `2`, and compares each run's output with a
binary reference. Output:

```text
fault sweep: photonic noise=4.0, 300 runs, policy=native
redundant channels  correct runs  corrected  detected  silent wrong
        0        6        95.0%          0         0            15
        1        7        90.3%          0        29            29
        2        8        98.3%         63         4             5
```

Column meanings:

| Column | Meaning |
|---|---|
| `redundant` | Extra channels requested |
| `channels` | Total channels actually selected |
| `correct runs` | Fraction of trials whose output matched the binary reference |
| `corrected` | Total RRNS corrections across trials |
| `detected` | Total detected-but-uncorrectable results |
| `silent wrong` | Trials whose output was wrong without a loud abort |

The counter-intuitive result — one redundant channel performing worse than none at 4° — is a
real property of correct-in-place decoding when faults strike multiple channels. SOP v2.1
finding F-1 and design rule DR-1 explain it. The current snapshot does not implement
`--retries`; that is the v0.2 remedy.

### 1.8 Exit behaviour

- `selftest` exits 0 on success; an assertion failure raises `AssertionError`.
- `ir`, `bench`, `run`, `sweep` exit 0 on success.
- Syntax, name, division, step-limit, and fit errors terminate with a non-zero exit.
- `range_fault` and `silent_corruption` are diagnostics, not process failures.

---

## 2. `radix_bridge_sim.py`

### 2.1 Synopsis

```text
python radix_bridge_sim.py [--radix R | --train | --pack | --photonic] [options]
```

If no mode flag is given, the tool prints the analytic SER table for all radices.

### 2.2 Options

| Option | Default | Meaning |
|---|---:|---|
| `--radix` | — | Run Monte Carlo for this radix |
| `--sigma-mv` | `19.0` | Voltage noise σ in mV |
| `--symbols` | `2_000_000` | Monte Carlo symbol count |
| `--train` | off | Level Training + Adaptive Radix |
| `--drift-mv` | `40.0` | Inner-level drift bound for training |
| `--pack` | off | Lossless packing table |
| `--photonic` | off | Photonic phase arithmetic and noise table |

Mode precedence in the code is: `--pack`, then `--photonic`, then `--train`, then `--radix`,
then the default table.

### 2.3 Default table

```bash
python radix_bridge_sim.py --sigma-mv 45
```

Prints radix, bits/symbol, half-margin, margin/σ, raw SER, and a verdict against `1e-6`. This is
an analytic calculation; it is not Monte Carlo.

### 2.4 Monte Carlo

```bash
python radix_bridge_sim.py --radix 4 --sigma-mv 45 --symbols 2000000
```

Output:

```text
radix 4, sigma 45.0 mV, 2,000,000 symbols
  analytic SER : 2.285e-03
  Monte Carlo  : 2.272e-03
  bit error rate  Gray: 1.136e-03   natural binary: 1.520e-03   (Gray advantage 1.34x)
  note: Monte Carlo cannot resolve rates below ~1e-7 at this size; ...
```

For non-power-of-two radices, bit-error fields are omitted.

### 2.5 Level training

```bash
python radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40
```

Prints candidate radices from 16 down to 2, trained vs untrained SER, the selected radix, and
whether Binary Safe Mode was entered. The target SER is `1e-6`.

### 2.6 Packing

```bash
python radix_bridge_sim.py --pack
```

Prints record-setting packings and the 5-trit/8-bit correction, then verifies a 19-bit value
through 12 trits and back.

### 2.7 Photonic

```bash
python radix_bridge_sim.py --photonic
```

Prints the phase-arithmetic explanation, verifies index-phase multiplication for primes 3–31,
and prints the level-slip table for phase noise 0.5°, 1°, 2°, and 4°.

### 2.8 Flags from the specification that are not implemented

SOP-NB-ARCH-003 v2.1 describes v0.2 options that this snapshot does not provide:

```text
--carrier chronon-phase
--sigma-ps
--ecc n,t
--importance
--selftest          (simulator self-test)
```

Passing them produces an argparse error. They are tracked in [ROADMAP.md](ROADMAP.md).

---

## 3. Common recipes

```bash
# Correctness
python nbx.py selftest

# Planner vs forced policies
python nbx.py bench examples/poly.rx
python nbx.py bench examples/hash.rx
python nbx.py bench examples/tiny.rx --carrier voltage --noise 5

# Noisy photonic execution
python nbx.py run examples/hello.rx --carrier photonic --noise 1 --redundant 2
python nbx.py run examples/hello.rx --carrier photonic --noise 6 --redundant 2

# Fault sweep
python nbx.py sweep examples/hello.rx --carrier photonic --noise 4 --policy native

# Simulator
python radix_bridge_sim.py --sigma-mv 19
python radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40
python radix_bridge_sim.py --radix 4 --sigma-mv 45 --symbols 20000000
python radix_bridge_sim.py --pack
python radix_bridge_sim.py --photonic
```

All commands are deterministic given the same seed, except where the Monte Carlo symbol count
is stated.

---

## 4. Environment notes

- Python 3.8 or newer. The code uses `math.prod` and `pow(a, -1, m)`, both available in 3.8.
- NumPy is required for `radix_bridge_sim.py`; install with
  `python -m pip install -r requirements.txt`.
- Console output is ASCII-only, so Windows code pages do not raise `UnicodeEncodeError`.
- Run `nbx.py` from the repository root because the self-test opens `examples/*.rx` relative to
  the current directory. This is a known v0.1 limitation; directory-independent paths are a
  v0.2 item.
