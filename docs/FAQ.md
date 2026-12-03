# Frequently asked questions

## General

### Is this real hardware?

No. This repository is a **software model**. It implements a compiler, a virtual machine, and
channel simulators. There is no silicon, photonic link, FPGA, or measurement in this codebase.
The results show that the logic is internally consistent and expose trade-offs; they do not
show that the architecture is physically realizable or faster.

### Does this replace binary computing?

No. The architecture deliberately keeps binary compatibility. Native islands do carry-free
arithmetic; everything above the Radix Bridge still speaks binary. The goal is to model where
conversion pays, not to remove binary.

### What is SOP-NB-ARCH-003?

It is the architecture specification that this code follows. Version 2.1 is included at
[`SOP-NB-ARCH-003-v2.1.html`](SOP-NB-ARCH-003-v2.1.html). It defines the layer stack (N0–N3,
N2.5, B2–B9), the Radix Bridge contract, the evidence audit, and the Phase 0–3 plan.

This repository is the **v0.1** reference toolchain. The SOP's "v0.2" companion includes
features that are not in this snapshot; see [ROADMAP.md](ROADMAP.md).

### Why Python?

Because the questions are about arithmetic, planning, and error models, not about execution
speed. Python's arbitrary-precision integers make RNS experiments readable and avoid accidental
host overflow. A production implementation would not use this code.

### Is the code production-ready?

No. It is a research prototype. It lacks retries, static range analysis, ECC, importance
sampling, and hardware calibration. It also has deliberate diagnostic shortcuts, such as a
shadow true value used to detect silent corruption.

---

## Residue arithmetic

### Why RNS?

Residue Number Systems turn addition, subtraction, and multiplication into independent
per-modulus operations. There are no carry chains between channels. That maps naturally onto
parallel physical channels (wavelengths, phases, time bins) and is the basis of the native
island model.

### What is the Radix Bridge?

The bridge is the boundary between the native domain and binary. In this code it appears as two
operations:

- `ENC`: binary → native (encode residues, apply carrier noise)
- `DEC`: native → binary (CRT reconstruct, return an integer)

The planner prices these crossings so that the program converts late and rarely.

### Why are comparison, division, and modulo binary-only?

They do not decompose into independent per-modulus operations. Ordering, sign, equality across
a wide range, and division by a runtime value need reconstruction or substantial additional
logic. Treating them as binary-only is a deliberate, conservative model of the boundary.

Note that modulo by a **fixed modulus** is exactly what RNS does natively. The `%` operator in
`.rx` takes a runtime divisor, so it is binary-only.

### Why does RRNS sometimes make things worse?

Because in-place correction can **miscorrect** a multi-channel fault. At 4° phase noise, one
redundant channel scores 90.3% correct versus 95.0% with none. The decoder detects some
failures but still returns a decoded value. The right fix is detect-and-retry, which is a v0.2
item. See [RESULTS.md](RESULTS.md) §4 and SOP finding F-1.

### Why can overflow be silently "corrected"?

RNS wraps modulo the product of the moduli. An out-of-range value looks like some other
legitimate residue pattern. With two redundant channels, the decoder can find a unique
legitimate-looking candidate and call it "corrected" when it is actually an alias of an
overflow. This is why `range N;` is a hard design contract and why static range analysis is on
the roadmap (O-1).

### Why 2 redundant channels for correction?

With two redundant channels, skipping any one channel leaves enough information to reconstruct
and check a candidate. A single faulty channel is outvoted by the consistent remainder. That
does not make multi-fault correction reliable, and it does not make overflow safe.

### Is 5 trits equal to 8 bits?

No, not bidirectionally. Five trits have `3^5 = 243` states, which is fewer than `2^8 = 256`.
Only 7 bits can be carried losslessly (88.3% efficiency). 8 bits would require 256 distinct
states. The native→binary direction can be one-way, but binary→native is not injective for all
8-bit words.

Twelve trits have `3^12 = 531,441` states, enough for 19 bits (`524,288`), at 99.90%
efficiency. That converter is a multiply-add unit, not a 256-entry ROM.

---

## Physics and modelling

### Why photonics?

Because counting matters. An 8-level voltage carrier can cover roughly ±419 with no room for
redundancy. A 32-level phase carrier can cover roughly ±7.2×10^13 with the same channel count.
The model therefore has room for many parallel coprime channels and redundancy. Whether a real
photonic link can hit those phase margins is a separate, unproven question.

### Is light "free" or magic?

No. The model counts phase noise only. It does not model modulation energy, detector
nonlinearity, crosstalk, thermal drift, or electro-optic conversion. In real photonic
accelerators, conversion energy is likely to dominate. The repository says this explicitly.

### How accurate is the noise model?

It is a first-order abstraction: independent Gaussian restoration noise per operation. It
understates correlated drift, burst errors, and non-Gaussian tails. It is useful for comparing
radices and redundancy strategies, not for predicting a real bit-error rate.

### Why does the planner sometimes choose native by a tiny margin?

Because the cost constants are relative model units, not measurements. For `poly.rx`, the
accumulator wins by 100 vs 98 (2%). That decision can flip if the constants change. SOP design
rule DR-7 says to calibrate the constants before trusting such a decision.

### What is Binary Safe Mode?

If level training cannot find a radix that meets the target symbol-error rate, the selector
falls back to radix 2. That guarantees a deterministic binary-compatible mode for boot and
recovery. It is a policy, not a hardware guarantee.

---

## Using the code

### Why does `selftest` only work from the repository root?

Because the v0.1 self-test opens `examples/*.rx` relative to the current directory. This is a
known limitation (SOP finding F-3); directory-independent paths are a v0.2 item. Run
`python nbx.py selftest` from the repository root.

### Why do I get a Unicode error on Windows?

That was a v0.1 bug: the report used `≈`, which is not representable in the legacy Windows code
page. The output is now ASCII-only, so it runs under both code pages and UTF-8 terminals. If
you patch the code yourself, keep console output ASCII.

### Which command should I run first?

```bash
python nbx.py selftest
python nbx.py bench examples/poly.rx
python radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40
```

Then read [RESULTS.md](RESULTS.md) for the interpretation and [ARCHITECTURE.md](ARCHITECTURE.md)
for how the pieces fit together.

### Can I add a new carrier?

Yes. Add a level count to `Carrier.LEVELS` and a branch in `Carrier.restore()`. If the noise
semantics are new, document the unit of `--noise` and add a simulator experiment. Keep the
planner and RNS layers unchanged.

### How do I report a wrong result?

Open an issue with the exact command, the observed output, the expected output, and the
version. If possible, reduce it to a minimal `.rx` program. Reproducible counterexamples are
the most valuable contribution.

---

## Evidence

### What do the 1,106 checks prove?

They prove internal consistency: CRT round-trips, single-fault RRNS correction, and identical
program output under the binary and native policies for the example programs. They do not prove
physical realizability, performance, or energy efficiency.

### Why not just run a huge Monte Carlo to show 1e-15?

Because it would need on the order of `1e15`–`1e16` symbols. That is not practical in this
model. The correct evidence is analytic plus importance sampling, cross-checked against
hardware measurements for correlated noise. That work is specified but not implemented here.

### Are the cost numbers comparable to joules or nanoseconds?

No. They are relative model units: native op 1, binary add 2, binary multiply 10, `ENC` 3,
`DEC` 8. They encode a qualitative intuition, not a measurement.

### What is the strongest result in the repository?

The clearest, most defensible results are:

- the planner's Convert-Late, Convert-Rare behaviour on `poly.rx` and `hash.rx`;
- the multi-fault miscorrection hazard in in-place RRNS correction;
- the 5-trit/8-bit packing correction;
- the channels-vs-margin trade-off in the photonic phase model.

None of these is a hardware performance claim.

---

## Contributing and citation

### How do I contribute?

See [CONTRIBUTING.md](../CONTRIBUTING.md). Good first contributions are independent checks of
the packing arithmetic, additional differential tests, and a correlated-noise model.

### How do I cite it?

Use [`CITATION.cff`](../CITATION.cff) or the BibTeX entry in the main
[README](../README.md#citation).

### What license applies?

MIT. See [LICENSE](../LICENSE).
