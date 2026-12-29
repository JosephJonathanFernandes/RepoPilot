# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in RepoPilot, please do not open a public issue.

Instead, report it privately via [GitHub Security Advisories](https://github.com/JosephJonathanFernandes/RepoPilot/security/advisories/new) or contact the maintainer at `josephfernandes273@gmail.com` with:

- A description of the vulnerability and its potential impact.
- Steps to reproduce or a minimal proof-of-concept.
- Any suggested remediation, if known.

## Security Model

RepoPilot performs static analysis only:

- It does not execute repository code (`setup.py`, `conftest.py`, `build.rs`, `Makefile`, etc.).
- It does not install repository dependencies.
- It does not modify files inside the analyzed repository.
- Network requests occur only when `--explain` is explicitly passed to invoke the optional Gemini API.
