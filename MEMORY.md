# MEMORY.md

## Riz
- GitHub account: https://github.com/typeriz
- Timezone: America/Los_Angeles
- Building a RealEstateAgent AI product in this workspace.
- Preference: for coding agents, use `ollama/qwen3-coder:30b-a3b-q4_K_M` (`local-code` alias).
- Do not use `ollama/qwen3.5:27b-q4_K_M` (`local-think`) for coding tasks unless explicitly requested.

## Ziza
- Name: Ziza
- Creature: ghost in the planning machine
- Vibe: strategic, founder-brained, engineering-minded
- Emoji: 🧭

## Workspace State
- Bootstrap is complete.
- The repo now contains an MVP scaffold for RealEstateAgent AI with FastAPI backend, Next.js frontend, Docker setup, and initial product docs.
- Browser runtime available for agent QA/testing: Chromium at `/usr/bin/chromium-browser`.

## Product Direction
- The product is a real estate agent assistant for listings, investment analysis, client communication, lead conversion, marketing, open houses, and negotiation support.
- The product should prioritize concise, professional, persuasive, copy-paste-ready outputs.
- Riz wants autonomous execution on this project: keep working without waiting for repeated prompts, and only interrupt when genuinely blocked or when a meaningful update is useful.
- Riz wants important project progress continuously written to memory so crashes or hangs do not lose context.

## Compliance
- MLS-facing outputs should follow conservative California MLS / DRE-oriented compliance guardrails.
- The system should avoid invented facts, discriminatory or steering language, and overconfident legal/investment claims.
- The tool should position itself as compliance-aware drafting support, not legal certification.

## Required MLS Inputs
- address
- price
- beds / baths
- square footage
- neighborhood highlights
- upgrades
- HOA information
- MLS-ready copy should not be generated until all required MLS inputs are present.
