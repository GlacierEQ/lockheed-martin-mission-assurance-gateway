# Mission Assurance Gateway

Independent GlacierEQ pre-side-effect assurance kernel for evidence-bound agentic actions.

> **Not affiliated.** This repository is not affiliated with, endorsed by, employed by, or deployed at Lockheed Martin.

## Purpose

Before an external side effect, prove that the requested action is policy-allowed, required public evidence is present and fresh, health/drift metrics remain inside finite bounds, and the idempotency key has not already been consumed.

An allowed receipt binds action + evidence Merkle-like root + policy fingerprint + metric fingerprint + idempotency key into a deterministic reservation token. A refusal identifies the exact failed condition and never authorizes execution.

## Proof

`python -m pytest -q` and `python scripts/operate.py`.

Install with `python -m pip install .`; the JSON CLI is `mission-assure`.

## Boundary

This is a portable assurance kernel. It does not claim Lockheed Martin infrastructure, mission data, or proprietary policy access.
