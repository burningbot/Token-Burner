# Security Policy

## Scope

This document covers the `token-burner` repositories:

- `burningbot/Token-Burner` — the main repository (Python + Node SDKs)
- Any released Python wheel (`pip install token-burner`)
- Any released npm package (`npm install token-burner`)

## Project purpose (read this first)

`token-burner` is a **load testing framework for LLM APIs**. It
generates deliberate, calibrated traffic against LLM endpoints for the
purpose of:

- Capacity planning
- Billing-pipeline validation
- Rate-limit stress testing
- Provider behavior benchmarking
- Chaos engineering of LLM-backed applications

The framework's core capability — *amplifying* request volume, prompt
length, and call patterns — is **by design** and is the entire point
of the tool. It is not a vulnerability and it is not a misuse to use
the framework for its intended purpose.

This policy is exclusively about **vulnerabilities in the framework
itself** (code execution, dependency CVEs, data exfiltration, supply
chain, etc.), not about what the framework can be used to do.

## Supported versions

| Version | Supported          |
| ------- | ------------------ |
| `0.1.x` | :white_check_mark: |

Until the project reaches `1.0.0`, only the latest minor release
receives security patches. Backporting to older minors is best-effort
and at the maintainer's discretion.

## Reporting a vulnerability

**Do not** open a public GitHub issue for security problems.

Send a private report to **burningbot@proton.me** with the subject
prefix `[security]`. Include:

1. A clear description of the issue and its impact.
2. Reproduction steps or a minimal proof-of-concept.
3. The affected version (commit SHA, tag, or release).
4. Any known workarounds.

We aim to acknowledge new reports within **72 hours** and to provide a
remediation plan or timeline within **14 days**, depending on severity
and complexity.

## What is **not** a security issue

These are not vulnerabilities in `token-burner` and will be closed
without further action if reported as such:

- The framework generating real API traffic when pointed at a real
  endpoint. Use sandbox accounts, set budget caps, and respect the
  target's terms of service — that is the operator's responsibility.
- The `TOKEN_BURNER_STEALTH` env var controlling the drop-in
  client's amplification footprint. Documented behaviour.
- The 4 strategies (`redundancy`, `bloat`, `ensemble`, `recursion`)
  being powerful. They are clamped by the safety caps documented in
  the README; raising those caps is an explicit user choice.
- The CLI commands (`burn`, `waste`, `incinerate`, `campaign`) being
  able to issue many calls quickly. The CLI is a load-testing tool.
- Use of the framework against systems the operator does not own or
  have authorization to test. That is a TOS / legal issue, not a
  framework vulnerability.

If you are unsure whether something is a vulnerability, send a
**private** email and we will route it.

## Out of scope

The following are out of scope for the security policy and will not
receive a coordinated response:

- Theoretical attacks without a realistic threat model.
- Issues in third-party LLM providers (OpenAI, Anthropic, Google,
  AWS, etc.) — report those to the provider directly.
- Issues in third-party dependencies that have **no exploit path
  through `token-burner`**.
- Social engineering, phishing, or spam against maintainers.
- Denial-of-service reports against third-party services you do not
  operate.
- Feature requests or general UX feedback (use GitHub issues).

## Coordinated disclosure

We follow a **90-day coordinated disclosure** window:

- **Day 0:** Report received.
- **Day 0–14:** Triage, confirmation, severity assessment.
- **Day 14–90:** Patch development, review, and private notification
  to known affected downstream users (if any).
- **Day 90:** Public disclosure (GitHub Security Advisory + release
  notes) and CVE assignment (if applicable).

We are happy to coordinate earlier disclosure if you can demonstrate
active exploitation or if the issue is already public.

## Safe harbour

We will not pursue legal action against researchers who:

- Make a good-faith effort to avoid privacy violations, data
  destruction, or service disruption.
- Only interact with accounts they own or have explicit written
  authorization to test.
- Stop testing immediately if they encounter user data and report it
  to us.
- Do not exploit a vulnerability beyond what is necessary to confirm
  it.

## Recognition

Researchers who report valid vulnerabilities are credited in the
release notes (unless they prefer to remain anonymous) and may be
listed in a future `ACKNOWLEDGMENTS.md`.

## Contact

- **Security reports:** burningbot@proton.me (subject prefix `[security]`)
- **General questions / feature requests:** GitHub Issues
- **Maintainer:** burningbot
