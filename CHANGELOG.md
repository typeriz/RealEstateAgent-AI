# Changelog

All notable changes to this project will be documented in this file.

## beta 0.75 - 2026-03-31

### Added
- In-app agent runtime for goal-driven assistant work, including structured run planning, step execution, approval-aware pause/resume, run summaries, and shared run cards across Command Center and the popup assistant.
- New agent runtime persistence and response wiring for active runs, run steps, session run state, and approval decisions.
- Chat-aware managed download review so the assistant can resolve files from the Downloads shelf by name, read supported file types, summarize findings, and keep the selected download in context for follow-up actions.
- Shared chat cards for managed download reviews and ambiguous file match selection in both Command Center and Assistant Shell.
- In-page downloads viewer with inline preview support for PDFs, images, text, markdown, and CSV files.
- Provider-backed `Sent` folder support in Mail so sent Gmail messages can be browsed alongside Inbox, Drafts, and follow-up views.
- Safer shared date-format helpers for Command Center thread, message, and header timestamps.

### Changed
- Shifted the assistant from narrow one-off command handling toward an OpenClaw-style in-app operator model that can inspect context, build a plan, execute internal tools, pause for approval, and summarize what it completed.
- Updated Downloads so selecting a file or using `Preview` opens the file inside the right-hand detail pane instead of forcing an external tab first.
- Added deep-link preview behavior for Downloads so chat cards can route directly into `/downloads?download={id}&preview=1`.
- Updated mail and assistant action cards so successful send actions move from `Send` to explicit sent-state confirmation instead of leaving the card in a draft-looking state.
- Improved chat follow-up handling so phrases like `confirm that`, `attach that to an email draft`, and content questions about a previously reviewed download resolve against the active run or active file context.
- Adjusted the frontend dev startup flow so routine restarts no longer clear `.next` automatically and strand the app on stale chunk URLs.

### Fixed
- Fixed command-center email sends that were losing the active lead context on follow-up prompts like `send him a hello email`.
- Fixed direct email command parsing so subject/body text no longer gets folded into the lead reference during approval and send flows.
- Fixed stale failed email cards continuing to render as sendable draft actions.
- Fixed `Invalid Date` rendering across Command Center message cards, thread metadata, and session headers.
- Fixed downloads preview behavior so row selection immediately opens the preview instead of leaving the right pane in a placeholder state.
- Fixed managed-download review routing so prompts like `what did you find in the dummy disclosure` search the Downloads shelf instead of failing as missing documents.
- Fixed app restart instability caused by destructive frontend dev cache clearing on every launch.

### Safety and Reliability
- Preserved backend-controlled tool execution as the only mutation path for agent runtime actions.
- Kept approval gating in place for risky and external-facing actions while allowing lower-risk internal steps to continue respecting manual, assist, and auto modes.
- Expanded backend and frontend regression coverage around agent runtime flows, managed download review, mail send confirmation, downloads preview, timestamp rendering, and shared assistant surfaces.

## beta 0.53 - 2026-03-29

### Added
- Premium `Black Chrome` theme mode with a dedicated Chrome-only Ziza logo treatment.
- Universal live status bar across the main app so users can see overdue tasks, hot leads, upcoming events, and deal-risk alerts from any primary screen.
- Theme toggle regression coverage for the new three-mode theme system (`Dark`, `Chrome`, `Light`).

### Changed
- Replaced the old Command Center right-side `System Brief` rail with a cleaner top status-bar model that is easier to scan and routes directly to the relevant operational page.
- Made `Black Chrome` the premium dark variant with warmer graphite, copper, and bronze surfaces instead of the legacy blue-heavy dark styling.
- Updated the shared top chrome branding so Chrome mode uses a warmer plaque-style logo presentation while other themes keep the standard logo treatment.
- Smoothed alignment across the global shell and main app pages so cards and widgets sit on a more consistent top baseline.
- Softened light mode surfaces so bright white panels are easier on the eyes.

### Fixed
- Removed leftover hardcoded blue accents from Chrome-mode status treatments and top-frame glow behavior.
- Fixed theme-state defaults so fresh sessions initialize into the intended Chrome experience instead of falling back to the older dark presentation.

## beta 0.50 - 2026-03-29

### Added
- California real estate starter knowledge base with 500 structured entries for future retrieval and grounded assistant responses.
- Knowledge-base retrieval wiring so the assistant can answer California real estate questions with grounded results and light citations.
- Knowledge-aware document comparison against the California real estate knowledge base.
- Type-aware document intelligence for major real estate document classes such as loan estimates, purchase agreements, disclosure packages, inspection reports, addenda, listing packets, and escrow/title documents.
- Deal Timeline Intelligence with milestones, risks, missing actions, next-best actions, lead-page timeline UI, and assistant support for deal-status questions.
- Speed Layer improvements including quick actions, sticky lead action surfaces, bulk lead workflows, command palette/shortcut support, and Auto Mode for low-risk internal actions.
- Downloads shelf and managed artifact registration for generated files.
- Postgres + pgvector local development support, including local runtime configuration and isolated backend test database setup.
- Postgres readiness audit documentation in `docs/postgres-audit.md`.
- Release changelog tracking starting with this version.

### Changed
- Switched local development away from SQLite as the active app database and onto PostgreSQL with pgvector.
- Updated the primary assistant identity and provider presentation to consistently show `Ziza` instead of legacy provider labels.
- Reworked Command Center chat layout so the main chat flow is more prominent:
  - composer moved to the top
  - newest messages shown first
  - oversized command center hero reduced/moved out of the way
  - active context moved lower in the page
- Updated popup assistant shell layout to behave more like the primary assistant home chat:
  - composer moved to the top
  - newest messages shown first
  - daily intelligence collapsed by default
  - added `New Chat` to start a fresh popup thread
- Reframed daily intelligence `Handle` actions into explicit review-first staging flows rather than opaque execution language.
- Improved README coverage for the new assistant, document intelligence, deal timeline, downloads, and local Postgres setup.

### Fixed
- Resolved build failures around `AppointmentCard` typing and missing React DOM type support.
- Fixed `Dashboard unavailable: Failed to fetch` / `Workspace unavailable: Failed to fetch` by correcting CORS behavior on auth/error responses.
- Fixed command-center knowledge base cards so grounded answers render instead of only showing generic `Found X matches`.
- Added KB-to-web fallback for California real estate questions when the local knowledge base is not sufficient.
- Fixed assistant routing for lead memory/intelligence notes, including phrases like `add in memory`, `store in memory`, and `remember that`.
- Fixed combined create-lead-plus-memory flows so lead creation is not skipped when the same prompt also contains memory details.
- Fixed backend test pollution of the live app database by isolating test databases from the active local app DB.
- Hardened deal timeline milestone supersession, cache invalidation, missing-action logic, and risk de-duplication.
- Fixed popup assistant usability issues where chat output was visually buried behind older content or large intelligence panels.
- Restored `BASE_DIR` handling needed by downloads after the Postgres-first startup changes.

### Safety and Reliability
- Preserved approval flow for risky actions while allowing low-risk internal actions to auto-execute in the appropriate auto mode.
- Added stronger regression coverage around:
  - deal timeline hardening
  - popup assistant behavior
  - daily intelligence review staging
  - Postgres runtime expectations
  - knowledge base and document intelligence flows

### Notes
- Local development now assumes:
  - Windows-hosted code
  - WSL PostgreSQL backend
  - active app database in Postgres rather than the archived SQLite dev database
- The popup assistant and daily intelligence surfaces are now intentionally review-first and less intrusive, but still rely on the broader assistant approval architecture for high-risk actions.
