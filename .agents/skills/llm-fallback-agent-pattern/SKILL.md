---
name: llm-fallback-agent-pattern
description: Use in this repository when modifying LLM integration, intent parsing, structured outputs, fallback logic, agentTrace, llmWarnings, aiMode, LLM_ENABLE, LLM_MODE, LLM_API_KEY, LLM_BASE_URL, or MODEL_NAME behavior.
---

# LLM Fallback Agent Pattern

This skill captures the project's LLM plus rule fallback Agent pattern as a repo-level engineering guardrail. Do not promote it to user-level until the pattern is reused across multiple projects.

## Core Pattern

1. The LLM should not be the only decision source.
2. LLM output must pass schema, normalization, and validation.
3. LLM exceptions, timeouts, or malformed output must fall back to rule mode.
4. Fallback must not crash the main flow.
5. `/api/decide` should remain usable when the LLM is unavailable.
6. Responses should preserve `aiMode`, `llmWarnings`, or `agentTrace` for display, debugging, and evaluation.
7. Rule fallback is an engineering reliability design, not a temporary patch.

## Typical Configuration

- `LLM_ENABLE`
- `LLM_MODE=rule_only | intent_only | full`
- `LLM_API_KEY`
- `LLM_BASE_URL`
- `MODEL_NAME`

## Engineering Principles

1. Do not hard-code real API keys in code.
2. Do not commit `.env`.
3. Do not let the LLM directly produce an unchecked final API response.
4. Do not treat prompt output as trustworthy structured data.
5. Do not let abnormal LLM output break the main flow.
6. LLM warnings should be traceable, explainable, and display-friendly when possible.
7. If the LLM output schema changes, update related normalization, fallback, tests, and docs.

## Future Evolution

If this LLM plus rule fallback pattern becomes useful across several projects, consider extracting it into a user-level generic skill. For now, keep it repo-level.
