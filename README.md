# Meal Decision Copilot

> A FastAPI-based AI application for meal decision making: platform-score correction, multi-constraint ranking, Plan B, and Replan.

Meal Decision Copilot is **not another restaurant recommender**. A normal restaurant ranking answers "which shop has the highest platform score"; this project answers:

- Where should we go for this specific meal?
- Why is this better than the platform top-ranked shop?
- What trade-offs are we accepting?
- How long is it worth waiting?
- What should we order?
- What is the fallback if the first plan fails?

The system uses an LLM only for bounded tasks: intent parsing, Replan change understanding, and explanation generation. The final ranking is produced by a reproducible constraint and scoring workflow, not by an LLM directly choosing a restaurant.

Current data is synthetic demo data. It does not use real Meituan/Dianping merchant data, does not scrape real reviews, does not predict real queues, and does not represent real consumer advice.

## Core Positioning

```text
User input
-> mealIntent
-> constraintProfile
-> scoped candidate set
-> weightProfile
-> scoring / ranking
-> decision review
-> finalDecision / waitWorthAdvice / dishAdvice / Plan B
-> Replan when the situation changes
```

The product goal is to turn "I do not know where to eat" into an executable decision:

- `finalDecision`: the final pick and why
- `waitWorthAdvice`: whether it is worth waiting and the maximum suggested wait
- `distance cost`: approximate distance and arrival-cost reasoning from synthetic fields
- `dishAdvice`: recommended dishes, risky dishes, and budget-aware ordering notes
- `Plan B`: a fallback that keeps important constraints when the first plan fails
- `Replan`: structured re-decision after changes such as "one more person does not eat spicy food" or "the current shop is full"

## What Makes It AI-Application-Oriented

- **Structured context engineering**: natural language is normalized into `mealIntent`, `constraintProfile`, `candidateSetScope`, and Replan operations.
- **Agentic workflow**: the backend orchestrates intent parsing, constraint checking, scoring, review, Plan B generation, explanation, and Replan as a tool-chain style workflow.
- **Bounded LLM usage**: the LLM improves understanding and explanation, while deterministic modules own hard constraints and final ranking.
- **Explainable decision output**: the response exposes platform ranking, decision ranking, ranking-change reasons, evidence cards, and constraint satisfaction.
- **Synthetic evaluation boundary**: ranking evaluation and label-leakage checks are included, but all reported metrics are synthetic proxy checks, not real business outcomes.

## Feature Overview

| Area | Capability |
| --- | --- |
| Backend API | FastAPI endpoints for decision, Replan, diagnose, health, and tags |
| Intent parsing | Rule-first parsing with optional LLM enhancement and fallback |
| Constraint engine | Budget, cuisine, diet, wait, distance, group preference, and scene constraints |
| Ranking | Platform ranking vs decision ranking under the current meal context |
| Review layer | Hard-constraint review and constraint satisfaction summary |
| Plan B | Fallback plan with trigger conditions and trade-offs |
| Replan | Structured update after situation changes |
| Evidence | Explanation-only synthetic review evidence retrieval |
| Evaluation | Scenario audit, manual semantic check, data quality check, proxy ranking evaluation, label-leakage check |

## API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Simple health check |
| `GET` | `/api/health` | Detailed health check |
| `GET` | `/api/tags` | Tag configuration |
| `POST` | `/api/decide` | Main meal decision |
| `POST` | `/api/replan` | Replan after a change |
| `POST` | `/api/diagnose` | Single-restaurant fit diagnosis |

The generated OpenAPI docs are available at:

```text
http://localhost:8001/docs
```

## Local Setup

Recommended Python version: **Python 3.11+**.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app:app --host 0.0.0.0 --port 8001
```

Open:

```text
http://localhost:8001/
```

LLM configuration is optional. Without an API key, the project runs in rule/fallback mode.

```bash
copy .env.example .env
```

Do not commit `.env` or real API keys.

## Verification Commands

```bash
python -m pytest tests/ -q
python scripts/check_data_quality.py
python scripts/run_manual_semantic_check.py
python scripts/run_scenario_audit.py
python scripts/check_runtime_label_leakage.py
python scripts/evaluate_decision_ranking.py
```

`run_scenario_audit.py` requires the local API service to be running at `http://localhost:8001`.

Recent local verification:

- `pytest`: 736 passed
- `check_data_quality.py`: hard errors 0
- `runtime_label_leakage`: high-risk direct reads 0
- `decision_ranking_proxy_eval`: synthetic proxy evaluation only

## Data Boundary

This repository uses synthetic restaurant data for demo and testing.

It does **not**:

- use real Meituan or Dianping merchant data
- scrape real platform reviews
- predict real queue time or real waiting status
- identify real fake-review merchants
- claim real users, online traffic, or business impact
- provide real consumer advice

Real production use would require authorized merchant data, review data, menu data, queue state, location data, user consent, monitoring, logging, and compliance review.

## Resume-Safe Project Description

**Meal Decision Copilot: Multi-constraint AI decision workflow for meal planning**

Built a FastAPI-based AI application that converts natural-language meal needs into structured context, applies hard/soft constraints, ranks candidate restaurants with a reproducible scoring workflow, and returns final decision, wait advice, dish advice, Plan B, and Replan results. LLMs are used for bounded intent/explanation tasks, while final ranking is controlled by deterministic constraint and scoring modules.

## Documentation

- [JD alignment](docs/jd_alignment.md)
- [Interview guide](docs/interview_guide.md)
- [Failure cases and boundaries](docs/failure_cases.md)
- [Final checklist](docs/final_checklist.md)
- [Submission summary](docs/submission_summary.md)
- [Evidence and evaluation layer](docs/evidence_and_evaluation.md)
- [Agent design](docs/agent_design.md)
- [Deployment checklist](docs/deploy_checklist.md)
- [API contract](nocode_api_contract.md)
