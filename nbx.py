#!/usr/bin/env python3
"""
NBX 0.1.0 - Native-Valued compiler + virtual machine
Reference toolchain for SOP-NB-ARCH-003 v2.1 (Radix Bridge architecture).

Pipeline:  source (.rx) -> lexer -> parser -> AST -> cost-model domain planner
           -> three-address IR (ops tagged N=native residue island, B=binary)
           -> VM with lazy Radix-Bridge crossings (ENC = binary->native, DEC = native->binary)

Native domain = Redundant Residue Number System (RRNS): carry-free arithmetic on
parallel small-modulus channels, carried by a physical model (ideal / voltage / photonic phase).
The "Convert-Late, Convert-Rare" rule is enforced by the planner's crossing-aware cost model.
"""
import sys, re, math, random, argparse, itertools
from math import gcd
from collections import Counter

VDD = 0.8

# ───────────────────────── RNS / RRNS ─────────────────────────
def _coprime(ms):
    return all(gcd(a, b) == 1 for a, b in itertools.combinations(ms, 2))

def _search(cap, need, chosen, start, k):
    """smallest-product set of k pairwise-coprime moduli in [2,cap] with product >= need"""
    if len(chosen) == k:
        p = math.prod(chosen)
        return (p, sum(chosen), tuple(chosen)) if p >= need else None
    best = None
    left = k - len(chosen)
    for m in range(start, cap + 1):
        if any(gcd(m, c) != 1 for c in chosen):
            continue
        if math.prod(chosen) * m * cap ** (left - 1) < need:
            continue
        r = _search(cap, need, chosen + [m], m + 1, k)
        if r and (best is None or r[:2] < best[:2]):
            best = r
    return best

def choose_moduli(bound, max_level, redundant=0, prefer="margin"):
    """Pick legit moduli covering signed range [-bound,bound]; redundant moduli must exceed all legit ones.
    prefer='margin'  : smallest level count per channel (widest noise margin, more channels)
    prefer='channels': fewest channels (largest moduli, narrowest margin)"""
    need = 2 * bound + 1
    caps = range(2, max_level + 1) if prefer == "margin" else range(max_level, 1, -1)
    for cap in caps:
        for k in range(1, 12):
            if cap ** k < need:
                continue
            r = _search(cap, need, [], 2, k)
            if not r:
                continue
            legit = r[2]
            red = []
            for m in range(max(legit) + 1, max_level + 1):
                if len(red) == redundant:
                    break
                if all(gcd(m, c) == 1 for c in legit + tuple(red)):
                    red.append(m)
            if len(red) == redundant:
                return legit, tuple(red)
            continue  # no room above the legit moduli for redundancy at this cap
    cover = math.prod(max(p ** e for e in range(1, 8) if p ** e <= max_level) for p in range(2, max_level + 1)
                      if all(p % q for q in range(2, p)) )
    raise SystemExit(f"range ±{bound:,} with {redundant} redundant channel(s) does not fit a {max_level}-level carrier "
                     f"(coprime channels of <= {max_level} levels cover at most about ±{cover // 2:,}). "
                     f"Lower 'range N;', use fewer redundant channels, or a carrier with more levels (photonic).")

class RNS:
    def __init__(self, legit, red=()):
        self.leg, self.red = tuple(legit), tuple(red)
        self.m = self.leg + self.red
        self.n = len(self.m)
        self.ML, self.MT = math.prod(self.leg), math.prod(self.m)
        self.V = (self.ML - 1) // 2

    def enc(self, v):
        return [v % m for m in self.m]

    def crt(self, res, skip=None):
        idx = [i for i in range(self.n) if i != skip]
        M = math.prod(self.m[i] for i in idx)
        x = 0
        for i in idx:
            Mi = M // self.m[i]
            x += res[i] * Mi * pow(Mi, -1, self.m[i])
        return x % M, M

    def _legit(self, x, M):
        return x <= self.V or x >= M - self.V

    def _signed(self, x, M):
        return x if x <= self.V else x - M

    def decode(self, res):
        """returns (value, status): ok | corrected | detected"""
        x, M = self.crt(res)
        if not self.red:
            return (x if x <= M // 2 else x - M), "ok"
        if self._legit(x, M):
            return self._signed(x, M), "ok"
        if len(self.red) >= 2:
            cands = []
            for i in range(self.n):
                xi, Mi = self.crt(res, skip=i)
                if self._legit(xi, Mi):
                    cands.append(self._signed(xi, Mi))
            if len(cands) == 1:
                return cands[0], "corrected"
        return self._signed(x, M) if x <= self.V else x - M, "detected"

# ───────────────────────── physical carriers ─────────────────────────
class Carrier:
    """Per-operation restoration noise model for one residue channel (mod m)."""
    LEVELS = {"ideal": 32, "voltage": 8, "photonic": 32}
    def __init__(self, kind="ideal", noise=0.0, rng=None):
        self.kind, self.noise, self.rng = kind, noise, rng or random.Random(1)
        self.max_level = self.LEVELS[kind]

    def restore(self, res, mods):
        if self.kind == "ideal" or self.noise == 0:
            return list(res)
        out = []
        for k, m in zip(res, mods):
            if self.kind == "voltage":      # noise = sigma in mV; spacing = Vdd/(m-1); edges saturate
                sig = self.noise / 1000 / (VDD / (m - 1))
                out.append(min(max(round(k + self.rng.gauss(0, sig)), 0), m - 1))
            else:                           # photonic: noise = phase sigma in degrees; level = 360/m degrees; wraps
                sig = self.noise * m / 360
                out.append(round(k + self.rng.gauss(0, sig)) % m)
        return out

# ───────────────────────── lexer / parser ─────────────────────────
TOKRE = re.compile(r'[ \t\r]*(?:(\n)|(#[^\n]*)|(\d+)|([A-Za-z_]\w*)|(==|!=|<=|>=|[-+*/%<>=(){};,]))')
KEYWORDS = {"let", "native", "if", "else", "while", "print", "range"}

def lex(src):
    toks, pos, line = [], 0, 1
    while pos < len(src):
        m = TOKRE.match(src, pos)
        if not m:
            if src[pos:].strip() == "":
                break
            raise SyntaxError(f"line {line}: unexpected character {src[pos:pos+1]!r}")
        pos = m.end()
        if m.group(1): line += 1
        elif m.group(3): toks.append(("num", int(m.group(3)), line))
        elif m.group(4): toks.append(("kw" if m.group(4) in KEYWORDS else "id", m.group(4), line))
        elif m.group(5): toks.append(("op", m.group(5), line))
    toks.append(("eof", "", line))
    return toks

class Parser:
    def __init__(self, toks):
        self.t, self.i, self.sid = toks, 0, 0
    def peek(self): return self.t[self.i]
    def next(self): self.i += 1; return self.t[self.i - 1]
    def accept(self, kind, text=None):
        k, v, _ = self.peek()
        if k == kind and (text is None or v == text):
            return self.next()
    def expect(self, kind, text=None):
        tk = self.accept(kind, text)
        if not tk:
            k, v, ln = self.peek()
            raise SyntaxError(f"line {ln}: expected {text or kind}, found {v!r}")
        return tk
    def nid(self): self.sid += 1; return self.sid

    def program(self):
        out = []
        while self.peek()[0] != "eof":
            out.append(self.stmt())
        return out

    def block(self):
        self.expect("op", "{")
        out = []
        while not self.accept("op", "}"):
            out.append(self.stmt())
        return out

    def stmt(self):
        k, v, ln = self.peek()
        if self.accept("kw", "let"):
            name = self.expect("id")[1]; self.expect("op", "="); e = self.expr(); self.expect("op", ";")
            return ("assign", self.nid(), name, e, ln)
        if k == "id":
            self.next(); self.expect("op", "="); e = self.expr(); self.expect("op", ";")
            return ("assign", self.nid(), v, e, ln)
        if self.accept("kw", "print"):
            e = self.expr(); self.expect("op", ";"); return ("print", self.nid(), e, ln)
        if self.accept("kw", "range"):
            n = self.expect("num")[1]; self.expect("op", ";"); return ("range", n, ln)
        if self.accept("kw", "native"):
            return ("native", self.block(), ln)
        if self.accept("kw", "if"):
            c = self.expr(); a = self.block(); b = self.block() if self.accept("kw", "else") else []
            return ("if", self.nid(), c, a, b, ln)
        if self.accept("kw", "while"):
            c = self.expr(); return ("while", self.nid(), c, self.block(), ln)
        raise SyntaxError(f"line {ln}: unexpected {v!r}")

    def expr(self):
        l = self.add()
        k, v, _ = self.peek()
        if k == "op" and v in ("==", "!=", "<", ">", "<=", ">="):
            self.next(); l = ("bin", v, l, self.add())
        return l
    def add(self):
        l = self.mul()
        while self.peek()[0] == "op" and self.peek()[1] in "+-":
            op = self.next()[1]; l = ("bin", op, l, self.mul())
        return l
    def mul(self):
        l = self.unary()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/", "%"):
            op = self.next()[1]; l = ("bin", op, l, self.unary())
        return l
    def unary(self):
        if self.accept("op", "-"): return ("neg", self.unary())
        return self.atom()
    def atom(self):
        k, v, ln = self.peek()
        if k == "num": self.next(); return ("num", v)
        if k == "id": self.next(); return ("var", v)
        if self.accept("op", "("):
            e = self.expr(); self.expect("op", ")"); return e
        raise SyntaxError(f"line {ln}: unexpected {v!r} in expression")

# ───────────────────────── planner (cost model) ─────────────────────────
ENC_COST, DEC_COST, MUL_GAIN, ADD_GAIN = 3, 8, 9, 1   # relative units; native op cost = 1, binary mul ~10, add ~2

def eligible(e):
    k = e[0]
    if k in ("num", "var"): return True
    if k == "neg": return eligible(e[1])
    return e[1] in "+-*" and len(e[1]) == 1 and eligible(e[2]) and eligible(e[3])

def count_ops(e):
    k = e[0]
    if k in ("num", "var"): return 0, 0
    if k == "neg": return count_ops(e[1])[0] + 1, count_ops(e[1])[1]
    (o1, m1), (o2, m2) = count_ops(e[2]), count_ops(e[3])
    return o1 + o2 + 1, m1 + m2 + (e[1] == "*")

def reads(e, acc=None):
    acc = set() if acc is None else acc
    if e[0] == "var": acc.add(e[1])
    elif e[0] == "neg": reads(e[1], acc)
    elif e[0] == "bin": reads(e[2], acc); reads(e[3], acc)
    return acc

def flatten(prog, depth=0, forced=False, out=None):
    out = [] if out is None else out
    for s in prog:
        if s[0] == "assign":   out.append(dict(kind="assign", id=s[1], var=s[2], e=s[3], line=s[4], depth=depth, forced=forced))
        elif s[0] == "print":  out.append(dict(kind="print", id=s[1], e=s[2], line=s[3], depth=depth))
        elif s[0] == "native": flatten(s[1], depth, True, out)
        elif s[0] == "if":
            out.append(dict(kind="cond", id=s[1], e=s[2], line=s[5], depth=depth))
            flatten(s[3], depth, forced, out); flatten(s[4], depth, forced, out)
        elif s[0] == "while":
            out.append(dict(kind="cond", id=s[1], e=s[2], line=s[4], depth=depth + 1))
            flatten(s[3], depth + 1, forced, out)
    return out

def plan(prog, policy="auto"):
    st = flatten(prog)
    assigns = [s for s in st if s["kind"] == "assign"]
    info = {}
    dom = {s["id"]: ("N" if (eligible(s["e"]) and count_ops(s["e"])[0] > 0 and policy != "binary") else "B") for s in assigns}
    res = {}
    for s in assigns:
        res[s["var"]] = "N" if res.get(s["var"], "N") == "N" and dom[s["id"]] == "N" else "B"
    for _ in range(8):
        nd = {}
        for s in assigns:
            e = s["e"]; ok = eligible(e); ops, muls = count_ops(e)
            if s["forced"]:
                if not ok:
                    raise SyntaxError(f"line {s['line']}: native block allows only + - * (found a binary-only operator)")
                nd[s["id"]] = "N"; info[s["id"]] = (None, None); continue
            if not ok or ops == 0 or policy == "binary":
                nd[s["id"]] = "B"; info[s["id"]] = (None, None); continue
            if policy == "native":
                nd[s["id"]] = "N"; info[s["id"]] = (None, None); continue
            f = 10 ** s["depth"]
            gain = f * (muls * MUL_GAIN + (ops - muls) * ADD_GAIN)
            enc = sum(1 for v in reads(e) if res.get(v, "B") != "N")
            duse = 0
            for u in st:   # B-context readers of this variable
                if s["var"] in reads(u["e"]):
                    u_native = u["kind"] == "assign" and (dom.get(u["id"]) == "N" or u["forced"])
                    if not u_native:
                        duse += 10 ** u["depth"]
            pen = f * ENC_COST * enc + DEC_COST * duse
            nd[s["id"]] = "N" if gain > pen else "B"; info[s["id"]] = (gain, pen)
        nres = {}
        for s in assigns:
            nres[s["var"]] = "N" if nres.get(s["var"], "N") == "N" and nd[s["id"]] == "N" else "B"
        if nd == dom: break
        dom, res = nd, nres
    return dom, info, st

# ───────────────────────── IR generation ─────────────────────────
OPN = {"+": "add", "-": "sub", "*": "mul", "/": "div", "%": "mod",
       "==": "eq", "!=": "ne", "<": "lt", ">": "gt", "<=": "le", ">=": "ge"}

class Gen:
    def __init__(self, dom):
        self.code, self.dom, self.nt, self.nl = [], dom, 0, 0
    def T(self): self.nt += 1; return ("t", self.nt)
    def L(self): self.nl += 1; return f"L{self.nl}"
    def emit(self, *i): self.code.append(i)
    def expr(self, e, dom):
        k = e[0]
        if k == "num": return ("c", e[1])
        if k == "var": return ("v", e[1])
        if k == "neg":
            a = self.expr(e[1], dom); d = self.T(); self.emit("neg", d, a, None, dom); return d
        a = self.expr(e[2], dom); b = self.expr(e[3], dom); d = self.T()
        self.emit(OPN[e[1]], d, a, b, dom if e[1] in "+-*" else "B"); return d
    def stmts(self, prog):
        for s in prog:
            k = s[0]
            if k == "assign":
                d = self.expr(s[3], self.dom[s[1]]); self.emit("mov", ("v", s[2]), d, None, "B")
            elif k == "print":
                self.emit("print", None, self.expr(s[2], "B"), None, "B")
            elif k == "native":
                self.stmts(s[1])
            elif k == "if":
                c = self.expr(s[2], "B"); le, ln = self.L(), self.L()
                self.emit("jz", None, c, le, "B"); self.stmts(s[3])
                self.emit("jmp", None, None, ln, "B"); self.emit("label", le); self.stmts(s[4]); self.emit("label", ln)
            elif k == "while":
                top, end = self.L(), self.L()
                self.emit("label", top); c = self.expr(s[2], "B"); self.emit("jz", None, c, end, "B")
                self.stmts(s[3]); self.emit("jmp", None, None, top, "B"); self.emit("label", end)

def compile_src(src, policy="auto"):
    prog = Parser(lex(src)).program()
    bound = next((s[1] for s in prog if s[0] == "range"), 10 ** 6)
    dom, info, st = plan(prog, policy)
    g = Gen(dom); g.stmts(prog)
    report = []
    for s in st:
        if s["kind"] == "assign":
            gain, pen = info[s["id"]]
            why = "forced by native{}" if s["forced"] else (f"gain {gain} vs crossing cost {pen}" if gain is not None else ("no arithmetic (constant/copy)" if count_ops(s["e"])[0] == 0 else "binary-only operator or policy") if dom[s["id"]] == "B" else "policy")
            report.append(f"line {s['line']:>3}: {s['var']:<6} -> {'NATIVE island' if dom[s['id']]=='N' else 'binary       '}  ({why})")
    return g.code, bound, report

def fmt(o):
    if o is None: return "-"
    if isinstance(o, str): return o
    return {"c": str(o[1]), "v": o[1] if o[0] == "v" else "", "t": f"t{o[1]}"}[o[0]] if o[0] != "v" else o[1]

def listing(code):
    out = []
    for i in code:
        if i[0] == "label": out.append(f"{i[1]}:")
        elif i[0] == "mov": out.append(f"    {fmt(i[1])} = {fmt(i[2])}")
        elif i[0] == "print": out.append(f"    print {fmt(i[2])}")
        elif i[0] == "jz": out.append(f"    jz {fmt(i[2])}, {i[3]}")
        elif i[0] == "jmp": out.append(f"    jmp {i[3]}")
        else: out.append(f"    {fmt(i[1])} = {i[4]}.{i[0]} {fmt(i[2])}" + (f", {fmt(i[3])}" if i[3] is not None else ""))
    return "\n".join(out)

# ───────────────────────── virtual machine ─────────────────────────
class Reg:
    __slots__ = ("b", "r", "t")
    def __init__(self, b=None, r=None, t=0): self.b, self.r, self.t = b, r, t

def tdiv(a, b):
    if b == 0: raise ZeroDivisionError("division by zero")
    q = abs(a) // abs(b); return q if (a >= 0) == (b >= 0) else -q

BIN = {"add": lambda a, b: a + b, "sub": lambda a, b: a - b, "mul": lambda a, b: a * b,
       "div": tdiv, "mod": lambda a, b: a - b * tdiv(a, b),
       "eq": lambda a, b: int(a == b), "ne": lambda a, b: int(a != b), "lt": lambda a, b: int(a < b),
       "gt": lambda a, b: int(a > b), "le": lambda a, b: int(a <= b), "ge": lambda a, b: int(a >= b)}
NAT = {"add": lambda a, b, m: (a + b) % m, "sub": lambda a, b, m: (a - b) % m, "mul": lambda a, b, m: (a * b) % m}

class VM:
    def __init__(self, code, rns, carrier, limit=5_000_000):
        self.code, self.rns, self.car, self.limit = code, rns, carrier, limit
        self.vars, self.tmp, self.stats, self.out = {}, {}, Counter(), []
        self.labels = {i[1]: n for n, i in enumerate(code) if i[0] == "label"}

    def reg(self, o):
        if o[0] == "c": return Reg(o[1], self.rns.enc(o[1]), o[1])      # constants are exact (phase/level presets)
        if o[0] == "v":
            if o[1] not in self.vars: raise NameError(f"undefined variable {o[1]!r}")
            return self.vars[o[1]]
        return self.tmp[o[1]]

    def get_b(self, r):
        if r.b is None:                                                    # DEC crossing: native -> binary
            val, status = self.rns.decode(r.r)
            self.stats["DEC"] += 1; self.stats["cost"] += DEC_COST
            if status != "ok": self.stats["rrns_" + status] += 1
            r.b = val
        return r.b

    def get_r(self, r):
        if r.r is None:                                                    # ENC crossing: binary -> native
            r.r = self.car.restore(self.rns.enc(r.b), self.rns.m); self.stats["ENC"] += 1; self.stats["cost"] += ENC_COST
        return r.r

    def run(self):
        pc, steps, code = 0, 0, self.code
        while pc < len(code):
            steps += 1
            if steps > self.limit: raise RuntimeError("step limit exceeded (infinite loop?)")
            i = code[pc]; pc += 1
            if i[0] == "label": continue
            op, d, a, b, dom = i
            if op == "mov": self.vars[d[1]] = self.reg(a)
            elif op == "print":
                r = self.reg(a); v = self.get_b(r); self.out.append(v)
                if v != r.t: self.stats["silent_corruption"] += 1; self.out.append(f"!! silent corruption (true value {r.t})")
            elif op == "jmp": pc = self.labels[b]
            elif op == "jz":
                if self.get_b(self.reg(a)) == 0: pc = self.labels[b]
            elif op == "neg":
                A = self.reg(a)
                if dom == "N":
                    res = self.car.restore([(-x) % m for x, m in zip(self.get_r(A), self.rns.m)], self.rns.m)
                    R = Reg(None, res, -A.t); self.stats["native_ops"] += 1; self.stats["cost"] += 1
                else: R = Reg(-self.get_b(A), None, -A.t); self.stats["binary_ops"] += 1; self.stats["cost"] += 2
                self.tmp[d[1]] = R
            else:
                A, B = self.reg(a), self.reg(b)
                t = BIN[op](A.t, B.t)
                if dom == "N":
                    ra, rb = self.get_r(A), self.get_r(B)
                    res = self.car.restore([NAT[op](x, y, m) for x, y, m in zip(ra, rb, self.rns.m)], self.rns.m)
                    R = Reg(None, res, t); self.stats["native_ops"] += 1; self.stats["cost"] += 1
                    if abs(t) > self.rns.V and not self.stats["range_fault"]:
                        self.stats["range_fault"] = 1
                else: R = Reg(BIN[op](self.get_b(A), self.get_b(B)), None, t); self.stats["binary_ops"] += 1; self.stats["cost"] += 10 if op == "mul" else 2
                self.tmp[d[1]] = R
        return self.out

def execute(src, policy="auto", carrier="ideal", noise=0.0, redundant=0, seed=1, bound=None):
    code, rng_bound, report = compile_src(src, policy)
    car = Carrier(carrier, noise, random.Random(seed))
    legit, red = choose_moduli(bound or rng_bound, car.max_level, redundant)
    vm = VM(code, RNS(legit, red), car); out = vm.run()
    return out, vm.stats, vm.rns, code, report

def stats_block(vm_stats, rns, car_kind, noise):
    s = vm_stats
    bits = math.ceil(math.log2(rns.ML))
    lines = [f"moduli      : legit {list(rns.leg)}" + (f" + redundant {list(rns.red)}" if rns.red else "") + f"  (range +/-{rns.V:,} ~ {bits}-bit, {rns.n} parallel channels, max {max(rns.m)} levels)",
             f"carrier     : {car_kind}" + (f" (noise {noise})" if noise else ""),
             f"ops         : native {s['native_ops']} ({s['native_ops']*rns.n} channel-ops, zero carry chains) | binary {s['binary_ops']}",
             f"crossings   : ENC {s['ENC']} + DEC {s['DEC']} = {s['ENC']+s['DEC']} bridge crossings",
             f"cost model  : {s['cost']} units (native op 1, binary add 2, binary mul 10, ENC 3, DEC 8 - model units, NOT measurements)"]
    if rns.red: lines.append(f"RRNS        : corrected {s['rrns_corrected']} | detected-uncorrectable {s['rrns_detected']}")
    if s["range_fault"]: lines.append("WARNING     : a native value exceeded the declared range; raise 'range N;' (RNS overflow wraps silently!)")
    if s["silent_corruption"]: lines.append(f"CORRUPTION  : {s['silent_corruption']} printed value(s) were wrong")
    return "\n".join(lines)

# ───────────────────────── CLI ─────────────────────────
def selftest():
    rnd = random.Random(7); n = 0
    for red in (0, 2):
        leg, rd = choose_moduli(10 ** 6, 32, red); R = RNS(leg, rd)
        for _ in range(300):
            v = rnd.randint(-10 ** 6, 10 ** 6); assert R.decode(R.enc(v))[0] == v; n += 1
    leg, rd = choose_moduli(10 ** 5, 32, 2); R = RNS(leg, rd)
    for _ in range(500):                       # every single-channel fault must be corrected
        v = rnd.randint(-10 ** 5, 10 ** 5); res = R.enc(v); i = rnd.randrange(R.n)
        res[i] = (res[i] + rnd.randint(1, R.m[i] - 1)) % R.m[i]
        assert R.decode(res) == (v, "corrected"); n += 1
    for f in ("hello", "poly", "hash"):
        src = open(f"examples/{f}.rx").read(); ref = execute(src, "binary")[0]
        for pol in ("auto", "native"): assert execute(src, pol)[0] == ref, (f, pol); n += 1
    print(f"selftest OK ({n} checks): CRT round-trip, RRNS single-fault correction, policy equivalence")

def main():
    ap = argparse.ArgumentParser(description="NBX native-valued compiler/VM (SOP-NB-ARCH-003 v2.1)")
    ap.add_argument("cmd", choices=["run", "ir", "bench", "sweep", "selftest"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--policy", default="auto", choices=["auto", "binary", "native"])
    ap.add_argument("--carrier", default="ideal", choices=list(Carrier.LEVELS))
    ap.add_argument("--noise", type=float, default=0.0, help="voltage: sigma in mV | photonic: phase sigma in degrees")
    ap.add_argument("--redundant", type=int, default=0, help="extra RRNS channels (2 = single-fault correction)")
    ap.add_argument("--range", type=int, default=None); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    if a.cmd == "selftest": return selftest()
    src = open(a.file).read()
    if a.cmd == "ir":
        code, bound, rep = compile_src(src, a.policy)
        print("# domain plan\n" + "\n".join(rep) + "\n\n# IR (N = native island, B = binary)\n" + listing(code)); return
    if a.cmd == "run":
        out, st, rns, _, rep = execute(src, a.policy, a.carrier, a.noise, a.redundant, a.seed, a.range)
        print("\n".join(map(str, out))); print("\n--- NBX report ---\n" + stats_block(st, rns, a.carrier, a.noise)); return
    if a.cmd == "sweep":
        ref = execute(src, "binary", bound=a.range)[0]; trials = 300
        print(f"fault sweep: {a.carrier} noise={a.noise}, {trials} runs, policy={a.policy}\n{'redundant':>9} {'channels':>8} {'correct runs':>13} {'corrected':>10} {'detected':>9} {'silent wrong':>13}")
        for red in (0, 1, 2):
            ok = cor = det = sil = 0
            try:
                for sd in range(trials):
                    out, st, rns, _, _ = execute(src, a.policy, a.carrier, a.noise, red, sd, a.range)
                    ok += out == ref; cor += st["rrns_corrected"]; det += st["rrns_detected"]; sil += st["silent_corruption"]
            except SystemExit as e:
                print(f"{red:>9}  (does not fit this carrier)"); continue
            print(f"{red:>9} {rns.n:>8} {ok/trials:>12.1%} {cor:>10} {det:>9} {sil:>13}")
        return
    print(f"{'policy':<8} {'native ops':>10} {'binary ops':>10} {'ENC':>6} {'DEC':>6} {'crossings':>9} {'cost':>7}   output")
    for pol in ("binary", "native", "auto"):
        out, st, rns, _, _ = execute(src, pol, a.carrier, a.noise, a.redundant, a.seed, a.range)
        print(f"{pol:<8} {st['native_ops']:>10} {st['binary_ops']:>10} {st['ENC']:>6} {st['DEC']:>6} {st['ENC']+st['DEC']:>9} {st['cost']:>7}   {out[-1] if out else ''}")

if __name__ == "__main__":
    main()
