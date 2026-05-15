---
name: meal-decision-project-context
description: Use in this repository when optimizing, reviewing, refactoring, adding tests, changing README or API behavior, changing frontend display, preparing competition materials, or packaging the Meal Decision Copilot project.
---

# Meal Decision Project Context

This is a v0.1 project-context skill. Keep it lightweight and update it as the project evolves.

## One-Line Positioning

Meal Decision Copilot is an AI multi-constraint decision Agent for local dining choices, not a simple restaurant recommendation ranker.

## Core Narrative

The project moves from platform score ranking to action-oriented decisions based on user constraints, waiting cost, risk detection, and tradeoff explanation.

## Main Entry Points

- FastAPI entry: `app.py`
- Core decision service: `services/agent.py`
- LLM integration and fallback: `services/llm_interface.py`
- Intent parsing: `services/intent_parser.py`
- Restaurant data: `data/restaurants.json`
- Frontend display: `static/index.html`, `static/app.js`

## Main APIs

- `/api/decide`
- `/api/replan`
- `/api/tags`
- `/health`
- `/debug`

## Main Output Fields

- `finalDecision`
- `waitWorthAdvice`
- `dishAdvice`
- `planB`
- `evidenceCards`
- `agentTrace`
- `decisionRanking`
- `whyRankingChanged`
- `weightProfile`
- `llmWarnings`
- `aiMode`

## Working Principles

1. Before editing, check whether the API contract is affected.
2. Before editing, check whether NoCode integration is affected.
3. Before editing, check whether README or presentation narrative is affected.
4. Before editing, check whether frontend display is affected.
5. Before editing, check whether evaluation or tests are affected.
6. Do not reduce the project to a recommendation system.
7. Do not casually remove explainability, fallback, trace, or contract-related design.
