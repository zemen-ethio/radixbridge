#!/usr/bin/env python3
"""
radix_bridge_sim.py - Phase 0 channel simulator for the Radix Bridge Unit (SOP-NB-ARCH-003 v2.1)

  python3 radix_bridge_sim.py                         # SER table for all radices at the given noise
  python3 radix_bridge_sim.py --radix 4 --sigma-mv 45 --symbols 20000000   # Monte Carlo + Gray vs natural coding
  python3 radix_bridge_sim.py --train --sigma-mv 25 --drift-mv 40          # Level Training + Adaptive Radix + Binary Safe Mode
  python3 radix_bridge_sim.py --pack                  # lossless bits<->symbols packing capacity (corrects the 5-trit/8-bit claim)
  python3 radix_bridge_sim.py --photonic              # multiplication-as-phase-addition + phase-noise error table
"""
import argparse, math
import numpy as np

VDD = 0.8
Q = lambda x: 0.5 * math.erfc(x / math.sqrt(2))

def levels(r): return np.linspace(0, VDD, r)

def analytic_ser(r, sigma):
    h = VDD / (r - 1) / 2
    return 2 * (r - 1) / r * Q(h / sigma)

def mc(r, sigma_v, n, seed=1, chunk=2_000_000):
    rng = np.random.default_rng(seed); lv = levels(r); th = (lv[:-1] + lv[1:]) / 2
    k = int(math.log2(r)) if r & (r - 1) == 0 else None
    pc = np.array([bin(i).count("1") for i in range(max(r, 2))]); gray = np.arange(r) ^ (np.arange(r) >> 1)
    err = bg = bn = done = 0
    while done < n:
        m = min(chunk, n - done); tx = rng.integers(0, r, m)
        rx = np.searchsorted(th, lv[tx] + rng.normal(0, sigma_v, m)); e = tx != rx
        err += int(e.sum())
        if k: bg += int(pc[gray[tx] ^ gray[rx]].sum()); bn += int(pc[tx ^ rx].sum())
        done += m
    return err / n, (bg / (n * k) if k else None), (bn / (n * k) if k else None)

def table(sigma_mv):
    s = sigma_mv / 1000
    print(f"noise sigma = {sigma_mv} mV, Vdd = {VDD} V\n{'r':>3} {'bits/sym':>8} {'half-margin':>12} {'margin/sigma':>12} {'raw SER':>10}  verdict (raw SER <= 1e-6 ?)")
    for r in (2, 3, 4, 5, 8, 16):
        h = VDD / (r - 1) / 2; ser = analytic_ser(r, s)
        print(f"{r:>3} {math.log2(r):>8.2f} {h*1000:>9.0f} mV {h/s:>12.1f} {ser:>10.1e}  {'OK' if ser <= 1e-6 else 'needs ECC / lower r'}")

def train(sigma_mv, drift_mv, target=1e-6, pilots=4000, seed=3):
    """Level Training (SOP section 5): pilot sweep -> per-level histogram -> thresholds at valleys -> adaptive radix."""
    rng = np.random.default_rng(seed); s = sigma_mv / 1000; d = drift_mv / 1000
    print(f"Level Training: sigma={sigma_mv} mV, inner-level drift up to +-{drift_mv} mV (outer levels anchored to 0 V / Vdd), target SER <= {target:g}\n")
    best = 2
    print(f"{'r':>3} {'bits/sym':>8} {'est. SER (trained)':>19} {'est. SER (untrained, midpoint)':>31}  decision")
    for r in (16, 8, 5, 4, 3, 2):
        nominal = levels(r); true = nominal.copy()
        if r > 2: true[1:-1] += rng.uniform(-d, d, r - 2)             # unknown per-level drift
        meas = np.array([(true[i] + rng.normal(0, s, pilots)).mean() for i in range(r)])  # pilot sweep means
        sig_est = float(np.mean([(true[i] + rng.normal(0, s, pilots)).std() for i in range(r)]))
        def ser(th):
            return sum(Q((th[j] - true[j]) / s) + Q((true[j + 1] - th[j]) / s) for j in range(r - 1)) / r
        trained = (meas[:-1] + meas[1:]) / 2; mid = (nominal[:-1] + nominal[1:]) / 2
        s_t, s_u = ser(trained), ser(mid)
        ok = s_t <= target and r > best - 1
        mark = ""
        if s_t <= target and best == 2 and r > 2: best = r; mark = "<== selected (highest radix meeting target)"
        print(f"{r:>3} {math.log2(r):>8.2f} {s_t:>19.1e} {s_u:>31.1e}  {mark}")
        if mark: break
    print(f"\nActive radix = {best}" + ("  -> BINARY SAFE MODE (legacy boot guaranteed)" if best == 2 else f"  -> {math.log2(best):.2f} bits per symbol"))

def pack():
    print("Lossless bits <-> symbols packing (binary->native must also be injective):  m bits fit in k symbols iff 2^m <= r^k\n")
    print(f"{'radix':>5} {'k symbols':>9} {'m bits':>7} {'efficiency m/(k*log2 r)':>24}")
    for r in (3, 5, 6, 7):
        for k in range(1, 40):
            m = math.floor(k * math.log2(r)); eff = m / (k * math.log2(r))
            if eff >= 0.99: print(f"{r:>5} {k:>9} {m:>7} {eff:>23.2%}"); break
    for r, k in ((3, 5), (3, 6), (5, 3)):
        m = math.floor(k * math.log2(r)); print(f"  note: {k} base-{r} symbols = {r**k} states -> only {m} bits losslessly ({m/(k*math.log2(r)):.1%}), "
              f"not {math.ceil(math.log2(r**k))}: {2**math.ceil(math.log2(r**k))} bit-patterns cannot all be represented")
    v = 0b1010101010101010101; t = []; x = v
    for _ in range(12): t.append(x % 3); x //= 3
    assert sum(d * 3 ** i for i, d in enumerate(t)) == v and v < 3 ** 12
    print(f"\nverified: 19-bit value {v} -> 12 trits {t[::-1]} -> back (lossless). Hardware: multiply-add converter, not a ROM.")

def photonic(sigma_deg_list=(0.5, 1, 2, 4)):
    print("Light does arithmetic: residue k mod m = phase 2*pi*k/m on one wavelength.")
    print("  ADD = add phases (a phase shifter). Wrap-around mod m is automatic: phase is already modulo 2*pi.")
    print("  MUL (prime m) = add *indices*: a*b = g^(log a + log b), i.e. one more phase shifter. Zero = dark channel.\n")
    primes = (3, 5, 7, 11, 13, 17, 19, 23, 29, 31)
    for p in primes:
        g = next(g for g in range(2, p) if len({pow(g, e, p) for e in range(p - 1)}) == p - 1)
        log = {pow(g, e, p): e for e in range(p - 1)}
        assert all(pow(g, (log[a] + log[b]) % (p - 1), p) == a * b % p for a in range(1, p) for b in range(1, p))
    print("  verified: index-phase multiplication is exact for primes 3,5,7,11,13,17,19,23,29,31 (all nonzero pairs)\n")
    print("Per-operation level-slip probability P = erfc( (pi/m) / (sigma_phase * sqrt2) )   [margin = half a level = pi/m rad]")
    ms = (7, 11, 16, 31)
    print(f"{'phase sigma':>12} " + " ".join(f"{'m='+str(m):>10}" for m in ms))
    for sd in sigma_deg_list:
        sr = math.radians(sd)
        print(f"{sd:>10} deg " + " ".join(f"{math.erfc((math.pi/m)/(sr*math.sqrt(2))):>10.1e}" for m in ms))
    print("\nSmaller moduli -> wider margin -> more parallel channels (wavelengths). Compiler trades channels vs margin (nbx.py choose_moduli).")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--radix", type=int); ap.add_argument("--sigma-mv", type=float, default=19.0)
    ap.add_argument("--symbols", type=int, default=2_000_000); ap.add_argument("--train", action="store_true")
    ap.add_argument("--drift-mv", type=float, default=40.0); ap.add_argument("--pack", action="store_true")
    ap.add_argument("--photonic", action="store_true")
    a = ap.parse_args()
    if a.pack: pack()
    elif a.photonic: photonic()
    elif a.train: train(a.sigma_mv, a.drift_mv)
    elif a.radix:
        s = a.sigma_mv / 1000; ser, bg, bn = mc(a.radix, s, a.symbols)
        print(f"radix {a.radix}, sigma {a.sigma_mv} mV, {a.symbols:,} symbols")
        print(f"  analytic SER : {analytic_ser(a.radix, s):.3e}\n  Monte Carlo  : {ser:.3e}" + ("  (no errors observed: SER below ~1/N, use the analytic value)" if ser == 0 else ""))
        if bg is not None: print(f"  bit error rate  Gray: {bg:.3e}   natural binary: {bn:.3e}   (Gray advantage {bn/bg:.2f}x)" if bg else "  bit errors: none observed")
        print(f"  note: Monte Carlo cannot resolve rates below ~1e-7 at this size; post-ECC 1e-15 targets need analytic or importance-sampling evidence, not simulation alone.")
    else: table(a.sigma_mv)
