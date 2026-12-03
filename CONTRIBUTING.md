# Contributing to RADIXBRIDGE

Thank you for considering a contribution. This is a research prototype, and the most valuable
contributions are **reproducible checks**, **counterexamples**, and **better models** — not
additional features for their own sake.

---

## Code of conduct

By participating, you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). Please report
unacceptable behaviour through the contact channel described there.

---

## Ways to contribute

| Contribution | Examples |
|---|---|
| Reproducible defect | A minimal `.rx` program where policies disagree, or where RRNS decodes incorrectly |
| Independent check | Recompute packing, CRT, or cost tables in another language |
| Model improvement | Correlated/burst noise, static range analysis, calibrated cost constants |
| Documentation | Clarify a derivation, fix a stale number, add a worked example |
| Test coverage | Differential fuzzing, edge cases, directory-independent tests |
| Hardware bridge | A Phase 1 FPGA design or measurement plan (proposal first) |

Before large work, open an issue describing the problem and the approach. This avoids
duplicating effort and keeps the scope aligned with the roadmap.

---

## Development setup

Requirements: Python 3.8+.

```bash
git clone https://github.com/zemen-ethio/RADIXBRIDGE.git
cd RADIXBRIDGE
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix:    source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

`nbx.py` uses only the standard library. `radix_bridge_sim.py` requires NumPy.

---

## Before opening a pull request

Run the full check set from the repository root:

```bash
python nbx.py selftest
python nbx.py ir examples/poly.rx
python nbx.py bench examples/poly.rx
python nbx.py bench examples/hash.rx
python nbx.py run examples/hello.rx --carrier photonic --noise 1 --redundant 2
python nbx.py sweep examples/hello.rx --carrier photonic --noise 4 --policy native
python radix_bridge_sim.py --pack
python radix_bridge_sim.py --photonic
python radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40
```

If your change affects a reported number, regenerate the relevant table in
[docs/RESULTS.md](docs/RESULTS.md) and include the command and environment.

---

## Coding guidelines

### General

- Keep the code readable and auditable. Small, explicit functions are preferred.
- Keep dependencies minimal. Do not add a dependency to `nbx.py`.
- Preserve deterministic behaviour. Seed all randomness; never rely on wall-clock time.
- Keep console output **ASCII-only** so Windows legacy code pages do not fail.
- Do not hide a failure. Prefer a loud diagnostic over a silent wrong value.
- Document model assumptions next to the model.

### Style

- Follow PEP 8 where practical.
- Use descriptive names for new concepts; the existing code is terse but intentional.
- Keep comments about **why**, not **what**.
- Add a docstring to any new public function or class.

### Arithmetic changes

If you change the planner, RNS, or carrier model:

1. Explain the expected effect on the example programs.
2. Run all three policies and confirm output equivalence.
3. Update the cost or error tables in `docs/RESULTS.md`.
4. Call out any decision that becomes sensitive to a constant.

### New simulator modes

- Add an argparse flag and a standalone function.
- Keep modes independent; do not make one mode call another implicitly.
- State the sample size and the resolution limit in the output.
- Do not present Monte Carlo zero as proof of a zero rate.

### Evidence discipline

Do not add a number to documentation unless a command in the repository produces it. If a
number comes from the specification or an external source, label it as such. Do not describe a
model result as a hardware measurement.

---

## Commit messages

Use a clear imperative subject, optionally with a conventional prefix:

```text
fix: stop appending corruption notes to program output
docs: correct 12-trit packing efficiency to 99.90%
feat: add detect-and-retry for detected RRNS faults
test: add directory-independent selftest
```

Keep one logical change per commit. Reference issues where applicable (`Refs #12`).

---

## Pull request checklist

- [ ] The change is scoped and described.
- [ ] `python nbx.py selftest` passes.
- [ ] Example programs still produce identical output under all policies.
- [ ] New behaviour has a test or a reproducible command.
- [ ] Documentation is updated, including `docs/RESULTS.md` if numbers changed.
- [ ] Console output remains ASCII-only.
- [ ] No hardware claim is implied by a model result.
- [ ] The PR does not include generated caches, virtual environments, or build artefacts.

Use the repository's PR template. A maintainer will review for correctness, evidence, and scope.

---

## Reporting bugs

Include:

1. The exact command.
2. The observed output.
3. The expected output and why.
4. Python and NumPy versions, and the operating system.
5. A minimal `.rx` program or seed, if applicable.

Use the bug report issue template. Security-sensitive reports should follow
[SECURITY.md](SECURITY.md) instead of a public issue.

---

## Good first issues

- Add a directory-independent path test (SOP F-3).
- Verify all 524,288 words for the 12-trit ↔ 19-bit mapping (SOP F-4).
- Add a differential fuzzer that generates random `.rx` programs and compares policies.
- Add a counterexample or a proof for the 2%-margin planner decision on `poly.rx`.
- Improve the carrier-fit error message with the exact maximum cover for a given carrier.

---

## License

By contributing, you agree that your contribution is licensed under the [MIT License](LICENSE).
