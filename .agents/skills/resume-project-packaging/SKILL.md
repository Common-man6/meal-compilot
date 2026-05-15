---
name: resume-project-packaging
description: Use when generating or revising README content, competition submission text, demo scripts, originality statements, resume bullets, interview project explanations, portfolio copy, blog posts, or project retrospectives for this Meal Decision Copilot project.
---

# Resume Project Packaging

Position this project as an AI application engineering project, not a plain restaurant recommendation demo.

## Core Positioning

Do not describe the project as:

- A restaurant recommendation system.
- A large-model wrapper that recommends restaurants.
- A simple scoring and sorting demo.

Describe it as:

An AI multi-constraint decision Agent for local dining decisions. It considers budget, taste, distance, waiting cost, risk, and user preference, then produces an actionable dining decision with reasons, tradeoffs, waiting advice, and Plan B.

## Emphasize

1. Multi-constraint decision-making, not score sorting.
2. The shift from platform ranking to action decision.
3. The chain: Intent Parsing -> Weight Profile -> Scoring -> Ranking -> Explanation -> Plan B.
4. LLM plus rule fallback, without depending on LLM-only behavior.
5. FastAPI backend and clear API contract.
6. Explainable outputs such as `agentTrace`, `evidenceCards`, and `whyRankingChanged`.
7. Synthetic data as a compliant, controllable, reproducible experiment environment.
8. Engineering materials: tests, contract, demo script, originality statement, and data quality report.
9. Value in business constraint modeling, reliable delivery, and explainable decisions, not only prompting.

## Avoid

Do not claim this is a real Meituan production system.

Do not claim real merchant or real review integration unless the project actually has it.

Avoid vague hype such as revolutionary, disruptive, or fully automatic replacement.

Do not focus only on the model. Also explain engineering, evaluation, fallback, and business constraints.

Do not present synthetic data as real platform data.

## Messaging Heuristics

- Talk less about recommendation, more about making a decision.
- Talk less about scores, more about tradeoffs.
- Talk less about features, more about the decision chain.
- Talk less about model spectacle, more about engineering credibility.
- Talk less about using AI, more about where AI is useful and where rules protect reliability.
