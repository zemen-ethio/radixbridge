# The `.rx` language

NBX compiles a deliberately small imperative language. The language exists to expose the
boundary between carry-free native arithmetic (`+`, `-`, `*`) and binary-only operations
(comparison, division, modulo), not to be a general-purpose programming language.

---

## 1. Example

```text
# Native accumulator with a binary loop counter.
range 1000000000;
let x = 7;
let acc = 0;
let i = 0;
while i < 10 {
    acc = acc * x + i;
    i = i + 1;
}
print acc;
```

The planner keeps `acc` in a native residue island and leaves `i`, the comparison, and the
increment in binary. See `examples/poly.rx`.

---

## 2. Grammar

```ebnf
program     ::= { statement } EOF

statement   ::= "let" IDENT "=" expression ";"
              | IDENT "=" expression ";"
              | "print" expression ";"
              | "range" NUMBER ";"
              | "native" block
              | "if" expression block [ "else" block ]
              | "while" expression block

block       ::= "{" { statement } "}"

expression  ::= add [ comparison add ]
add         ::= mul { ( "+" | "-" ) mul }
mul         ::= unary { ( "*" | "/" | "%" ) unary }
unary       ::= "-" unary | atom
atom        ::= NUMBER | IDENT | "(" expression ")"
comparison  ::= "==" | "!=" | "<" | ">" | "<=" | ">="

IDENT       ::= [A-Za-z_] [A-Za-z0-9_]*
NUMBER      ::= [0-9]+
```

Notes:

- Comments begin with `#` and run to the end of the line.
- Keywords are reserved: `let`, `native`, `if`, `else`, `while`, `print`, `range`.
- Numbers are decimal only. There are no hexadecimal, binary, or floating-point literals.
- A negative literal is unary negation applied to a positive literal (`-5`).
- Comparisons are non-associative. `a < b < c` is a syntax error; write
  `(a < b) * (b < c)` if you need that meaning.
- Blocks are required for `if`, `else`, and `while`; single-statement bodies are not accepted.

---

## 3. Values and types

The only value type is a **signed integer**. The VM uses Python's arbitrary-precision
integers, so host-language overflow does not occur. Fixed-width behaviour is modelled only
through the declared native range.

Comparison operators produce `0` or `1`. Any nonzero condition is true.

Variables:

- `let x = e;` and `x = e;` are both accepted.
- `let` is documentary; assignment creates or updates a variable either way.
- There is no block scoping. All variables live in one flat dictionary for the whole program.
- Using a variable before any assignment raises `NameError`.

---

## 4. Operators

| Operator | Meaning | Native-eligible? | Notes |
|---|---|---|:---:|
| `+` | Addition | Yes | Per-modulus addition |
| `-` | Subtraction | Yes | Per-modulus subtraction |
| `*` | Multiplication | Yes | Per-modulus multiplication |
| unary `-` | Negation | Yes | Per-modulus negation |
| `/` | Truncating division | No | Truncates toward zero |
| `%` | Remainder | No | `a - b * trunc(a/b)` |
| `==` | Equal | No | Result `0` / `1` |
| `!=` | Not equal | No | Result `0` / `1` |
| `<` | Less than | No | Result `0` / `1` |
| `>` | Greater than | No | Result `0` / `1` |
| `<=` | Less than or equal | No | Result `0` / `1` |
| `>=` | Greater than or equal | No | Result `0` / `1` |

### Why comparison and division are binary-only

RNS represents a value by its residues. Ordering, sign, equality across a wide range, and
division by an arbitrary runtime value do not decompose into independent per-modulus
operations. They require reconstruction (a `DEC` crossing) or substantial extra logic.
Modelling that boundary honestly is the point of the project.

`%` is binary-only even though "modulo" is the native operation's basic building block,
because the right-hand operand is a runtime value and the result must be ordered/compared.
Modulo by a *fixed modulus* is exactly what RNS does natively.

### Division semantics

Division truncates toward zero:

```text
 7 /  2 =  3        -7 /  2 = -3
 7 / -2 = -3        -7 / -2 =  3
```

Remainder follows:

```text
a % b = a - b * trunc(a / b)
 7 %  2 =  1        -7 %  2 = -1
 7 % -2 =  1        -7 % -2 = -1
```

Division by zero raises `ZeroDivisionError` at runtime.

---

## 5. Statements

### Assignment

```text
let x = a * b + 1;
y = x - 2;
```

The planner assigns a domain to the arithmetic in the expression. Assigning a native value to
a variable does not itself force a conversion; the value keeps both representations lazily.

### `print`

```text
print expression;
```

`print` always materialises a binary value. If the expression is native, this is where the
`DEC` crossing happens. Each printed value appears on its own line.

### `range N;`

```text
range 1000000;
```

Declares that every native value satisfies `|v| ≤ N`. NBX uses `N` to choose moduli whose
legitimate product covers `[-N, N]`.

- Place `range` at the top level. A `range` inside a block is parsed but not used to size the
  arithmetic.
- If omitted, the default bound is `10^6`.
- RNS wraps silently on overflow. The VM sets a `range_fault` diagnostic if a native result
  exceeds the reconstructed legitimate range, but this is detection after the fact, not
  prevention.
- The chosen modulus product can cover a slightly larger range than `N` because it must be a
  product of coprime integers. Do not rely on the slack.

### `if` / `else`

```text
if x < 10 {
    y = x + 1;
} else {
    y = x - 1;
}
```

Conditions are always evaluated in the binary domain. Both branches are parsed; only one
executes.

### `while`

```text
while i < 10 {
    acc = acc * 3 + i;
    i = i + 1;
}
```

The VM has a 5,000,000-step limit to turn accidental infinite loops into a clear runtime error.

### `native { ... }`

```text
native {
    c = a * b + 17 * a - b;
}
```

Forces every arithmetic operation in the block into the native domain. If the block contains a
binary-only operator (`/`, `%`, comparison), compilation fails with a `SyntaxError` that names
the line. Use this directive when you want to test a native island deliberately rather than
trust the planner.

---

## 6. Domain planning

The planner maps each assignment to `N` or `B`; individual operations follow the assignment's
domain except that binary-only operators always execute in `B`.

| Source | Likely plan | Why |
|---|---|---|
| `c = a * b + 17 * a - b;` | Native | Only `+`, `-`, `*` |
| `acc = acc * x + i;` inside a loop | Native | Loop depth multiplies the gain |
| `i = i + 1;` inside the same loop | Binary | Its value is needed by the binary comparison |
| `h = (h * 31 + i) % 1000003;` | Binary | `%` is binary-only |
| `print c;` | Binary | Output needs a binary value |

The planner is a cost model, not a proof. Its constants are relative model units. Read the
domain plan printed by `nbx.py ir` and treat close margins with suspicion.

---

## 7. Complete examples

### 7.1 Native island

`examples/hello.rx`:

```text
range 1000000;
let a = 123;
let b = 456;
let c = a * b + 17 * a - b;
print c;
```

Plan: `c` is native; the constants are exact presets; `print` performs one `DEC` crossing.

### 7.2 Native accumulator, binary control

`examples/poly.rx`:

```text
range 1000000000;
let x = 7;
let acc = 0;
let i = 0;
while i < 10 {
    acc = acc * x + i;
    i = i + 1;
}
print acc;
```

Plan: `acc` is native; `i` and the comparison stay binary. The loop encodes `i` on each pass,
which the planner accepts because the native multiply-add gain is larger.

### 7.3 Binary-only loop

`examples/hash.rx`:

```text
range 100000000;
let h = 17;
let i = 0;
while i < 20 {
    h = (h * 31 + i) % 1000003;
    i = i + 1;
}
print h;
```

Plan: everything binary. `%` forces a crossing every iteration, so the planner correctly
declines to build a native island around it.

### 7.4 Voltage-compatible range

`examples/tiny.rx`:

```text
range 200;
let a = 7;
let b = 9;
let c = a * b + 5 * a - b;
print c;
```

The small range fits an 8-level voltage carrier with no redundant channels:

```bash
python nbx.py run examples/tiny.rx --carrier voltage --noise 5
```

---

## 8. Diagnostics

| Diagnostic | Cause |
|---|---|
| `SyntaxError: line N: expected ...` | Malformed statement or expression |
| `SyntaxError: line N: native block allows only + - *` | Binary-only operator inside `native { }` |
| `NameError: undefined variable 'x'` | Read before assignment |
| `ZeroDivisionError: division by zero` | `/` or `%` by zero |
| `RuntimeError: step limit exceeded` | Loop exceeds 5,000,000 VM steps |
| `SystemExit: range ±N ... does not fit` | Requested range/redundancy cannot fit the carrier |
| `range_fault` in report | A native result exceeded the declared range |
| `silent_corruption` in report | Printed value differs from the shadow true value |

---

## 9. Deliberate limitations

The language has no:

- functions, recursion, or procedures;
- arrays, structs, or pointers;
- strings, characters, or floating-point values;
- input statements (programs are self-contained);
- `break`, `continue`, or `return`;
- logical `and` / `or` / `not` (use arithmetic on `0`/`1` results);
- bitwise operators;
- `else if` syntax (nest an `if` inside `else`);
- block scoping;
- multiple files or modules.

These omissions keep the compiler small enough to audit and keep the native/binary boundary
visible. They are not claims that a real radix-aware language should omit them.
