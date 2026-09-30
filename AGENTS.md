# AGENTS.md — lockheed-martin-mission-assurance-gateway

**Company:** Lockheed Martin
**Domain:** Command Authority & Mission Assurance

## Quick Rules
- **Test command:** `PYTHONPATH=src pytest tests/ -v`
- **Lint:** `ruff check src/ tests/`
- **No drive-by edits** — load the skill first.

## Architecture
- `src/lockheed_martin_mission_assurance_gateway/core.py` — Domain logic (Command Authority & Mission Assurance)
- `tests/` — Verified test suite
- `.github/workflows/ci.yml` — Enforced CI pipeline
