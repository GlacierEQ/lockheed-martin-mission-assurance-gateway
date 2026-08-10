# Issue contract — Mission Assurance Gateway

## Problem
Agentic actions need proof-bound policy, drift, and circuit-breaking before execution in mission contexts.

## Desired outcome
A bounded, open, testable implementation of **Mission Assurance Gateway** that demonstrates Bind public evidence + policy + finite metrics + idempotency into a deterministic allow/deny receipt before side effects.

## Non-goals
- Lockheed Martin affiliation or proprietary integration
- Portfolio-wide scale/performance claims
- UI marketing site

## Acceptance
1. Mechanism module implements allow + refuse with structured receipts
2. pytest behavioral suite green
3. operate.py cold-start produces JSON receipt
4. Non-affiliation disclaimer preserved
