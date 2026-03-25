# MEMORY.md

## Riz
- GitHub account: https://github.com/typeriz
- Timezone: America/Los_Angeles
- Building a RealEstateAgent AI product in this workspace.
- Preference: for coding agents, use `ollama/qwen3-coder:30b-a3b-q4_K_M` (`local-code` alias).
- For coding sub-agents on this project, prefer a managed workflow where Claude plans the system and writes the task list, Qwen (`qwen3-coder:30b-a3b-q4_K_M`) writes the code, the executor runs it, Claude reviews the result, and Ziza manages the sub-agent as the engineering orchestrator.
- For the next sub-agent on this project, prefer launching Claude through Ollama with `ollama launch claude --model qwen3-coder:30b-a3b-q4_K_M` so the coding portion runs on the local LLM.
- Do not use `ollama/qwen3.5:27b-q4_K_M` (`local-think`) for coding tasks unless explicitly requested.

## Ziza
- Name: Ziza
- Creature: ghost in the planning machine
- Vibe: strategic, founder-brained, engineering-minded
- Emoji: 🧭

## Workspace State
- Bootstrap is complete.
- Browser runtime available for agent QA/testing: Chromium at `/usr/bin/chromium-browser`.
- RealEstateAgent AI is now a working local MVP with FastAPI backend, Next.js frontend, lightweight persistence, and product docs.
- Repo hygiene was improved so runtime-generated files/directories are excluded from git.

## Product Direction
- The product is a real estate agent assistant for listings, investment analysis, client communication, lead conversion, marketing, open houses, and negotiation support.
- The product should prioritize concise, professional, persuasive, copy-paste-ready outputs.
- Riz wants autonomous execution on this project: keep working without waiting for repeated prompts, and only interrupt when genuinely blocked or when a meaningful update is useful.
- Riz wants the engineer loop kept busy continuously on this project; keep moving forward without stalling between passes, and provide updates when asked or when there is a meaningful change.
- Riz wants important project progress continuously written to memory so crashes or hangs do not lose context.

## Current MVP Capabilities
- MLS listing generation with required MLS inputs
- California-oriented compliance notes and verification checklist for MLS outputs
- lead reply writing
- investment analysis with cap rate, cash flow, cash-on-cash return, and ROI
- file-based generation history persistence
- Recent History panel in the workspace UI
- copy-to-clipboard actions for key generated outputs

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

## Resume Priorities
- improve history UX/filtering
- refine persistence/storage structure if needed
- improve UI polish (success states, toasts, layout clarity)
- add stronger test coverage
