# Security policy

## Scope

RADIXBRIDGE is a **research prototype**, not production software. It has no network service,
authentication, secrets, or privileged system integration. It executes `.rx` programs with a
simple interpreter and a VM step limit.

The most relevant security-adjacent properties are:

- **Availability:** a `.rx` program can consume CPU until the 5,000,000-step limit is reached.
  Do not run untrusted programs in a context where CPU exhaustion matters.
- **Correctness:** the VM can return wrong results under modelled noise, RRNS miscorrection,
  or overflow. This is a correctness property, not a memory-safety vulnerability.
- **Input handling:** the parser and compiler assume trusted source files. They are not
  hardened against adversarial input.
- **Dependencies:** `nbx.py` uses only the Python standard library. `radix_bridge_sim.py` uses
  NumPy.

There is no sandbox. Do not execute untrusted `.rx` source files on a host where that matters.

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | Yes, for research use |

## Reporting a vulnerability

Please **do not open a public issue** for a security-sensitive report.

Use GitHub's private vulnerability reporting:

1. Open the repository on GitHub.
2. Go to **Security → Report a vulnerability**.
3. Include a description, the affected command or file, and a minimal reproduction.

You can expect an acknowledgement within a reasonable time. Because this is a volunteer
research project, no formal SLA is offered.

## What is not a vulnerability

- A model result that differs from real hardware.
- A wrong answer caused by a documented RRNS or overflow failure mode.
- Resource exhaustion from deliberately running a long program.
- The absence of features listed in the [roadmap](docs/ROADMAP.md).

If you are unsure, report it privately and it will be triaged.
