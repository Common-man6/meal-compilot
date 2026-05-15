---
name: fastapi-agent-contract-guard
description: Use when modifying app.py, services/agent.py, services/intent_parser.py, services/llm_interface.py, static/app.js, mock_response.json, nocode_api_contract.md, docs/api_contract_version.md, tests/test_api_contract.py, or any /api/decide, /api/replan, or /api/tags behavior that may affect the FastAPI Agent response contract.
---

# FastAPI Agent Contract Guard

Protect the FastAPI + Agent output contract so backend changes do not silently break the frontend, NoCode integration, mock responses, or contract tests.

## Contract Checklist

Before changing API-related code or docs, check:

1. Did `/api/decide` input or output structure change?
2. Did `/api/replan` input or output structure change?
3. Were key fields deleted, renamed, or changed to a different type?
4. Could NoCode integration fields break?
5. Could `mock_response.json` drift from real responses?
6. Does `nocode_api_contract.md` need an update?
7. Does `docs/api_contract_version.md` need an update?
8. Do `tests/test_api_contract.py` tests need to be added or updated?
9. Does `static/app.js` read any changed field?
10. Is the change backward compatible?

## High-Risk Fields

Treat these fields as high risk. Do not delete, rename, or change their type casually:

- `finalDecision`
- `planB`
- `waitWorthAdvice`
- `dishAdvice`
- `evidenceCards`
- `agentTrace`
- `decisionRanking`
- `whyRankingChanged`
- `weightProfile`
- `llmWarnings`
- `aiMode`
- `requestId`

## Change Principles

Prefer backward-compatible changes. Additive fields are safer than replacing old fields.

When field semantics change, update docs, mock responses, and contract tests together.

Do not bend API semantics only to simplify frontend rendering. Do not let NoCode-dependent fields change without an explicit contract update.

## Suggested Verification

- Run or recommend `tests/test_api_contract.py`.
- Manually call `/api/decide` and inspect the response shape.
- Check `static/app.js` for dependencies on changed fields.
- Check whether `nocode_api_contract.md` and `docs/api_contract_version.md` need updates.
