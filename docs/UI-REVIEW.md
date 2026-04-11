# UI Review

Date: 2026-04-10
Scope: frontend shell, dashboard, command center, leads, lead studio, workspace
Artifacts reviewed: live desktop and mobile screenshots in `tmp/ui-review/`

## Score Summary

Overall: 15/24

| Pillar | Score | Notes |
| --- | --- | --- |
| Copywriting | 3/4 | Voice is consistent and product-specific, but labels often compete and repeat. |
| Visuals | 3/4 | Strong brand direction and polish, but too many equally heavy panels reduce clarity. |
| Color | 3/4 | Theme system is coherent, though orange is overused as both brand and urgency signal. |
| Typography | 2/4 | Good headline presence, but small utility text and dense cards hurt scanning. |
| Spacing | 2/4 | Most screens are over-packed; desktop and mobile both feel vertically expensive. |
| Experience Design | 2/4 | The AI workflow is not yet simplified enough for fast action or first-run onboarding. |

## What Is Working

- The app has a distinct visual identity instead of default SaaS styling.
- Cross-surface consistency is high: dashboard, workspace, command center, and studio clearly belong to the same product.
- The core product bet is visible everywhere: AI-assisted triage, drafting, and routing.

## Top Issues

### 1. The shell wins too much attention, especially on mobile

The fixed nav rail, fixed chrome, theme switcher, live-status bar, and assistant bubble consume too much of the first screen. On mobile, the chrome collapses into stacked controls with clipped status text and wasted vertical space before the user reaches the primary task.

Relevant code:
- `frontend/app/layout.module.css`
- `frontend/components/Navigation.module.css`
- `frontend/components/SystemChrome.module.css`

### 2. Command Center feels like a dashboard, not an AI conversation workspace

The main AI surface asks the user to parse threads, quick prompts, composer, workflow cards, and a right-hand context rail at once. The composer appears before the transcript, which weakens the core chat mental model and makes the “AI home” feel fragmented.

Relevant code:
- `frontend/components/command-center/CommandCenterPage.tsx`
- `frontend/components/command-center/CommandCenter.module.css`

### 3. New-team onboarding is a dead end in leads and lead studio

A fresh account lands on impressive-looking shells with empty queues, secondary actions, and studio CTAs, but no guided path to create the first lead, import data, or understand what to do next. The empty state is visually quiet but product-wise too passive.

Relevant code:
- `frontend/app/leads/page.tsx`
- `frontend/app/leads/studio/page.tsx`

### 4. Workspace information density is too high for decision-making

The operations desk tries to show queue selection, saved views, studio promotion, watch utilities, inventory cards, listing detail, related contacts, and AI recommendations in one glance. The result is brand-consistent but cognitively expensive, especially with repeated recommendation cards in the right rail.

Relevant code:
- `frontend/app/workspace/page.tsx`
- `frontend/app/workspace/page.module.css`

## Priority Fix Plan

### Phase 1: Fix the shell and responsiveness

Goal: make the app easier to read before touching deeper workflows.

1. Reduce chrome height and visual weight.
2. Collapse theme controls into a single menu on tablet/mobile.
3. Replace the always-on live-status sentence with a compact badge plus optional drawer.
4. Hide or dock the assistant bubble so it does not float over primary content.
5. Rework the mobile nav into a true task bar with 4-5 primary destinations and an overflow sheet.

Success criteria:
- The first mobile viewport shows page title plus meaningful task content.
- No status or theme text truncates in the top chrome.
- The shell uses one clear hierarchy: nav first, page title second, utility controls last.

### Phase 2: Restructure the AI workflow surfaces

Goal: make AI actions feel linear and fast.

1. Rebuild Command Center around one primary column:
   thread header, transcript, composer dock.
2. Move quick prompts into a collapsible starter tray instead of keeping them permanently above the composer.
3. Convert the right context rail into tabs or a drawer that opens on demand.
4. Anchor the composer at the bottom of the chat, not above the transcript.
5. Treat AI recommendation cards as linked context, not a second competing feed.

Success criteria:
- A user can open Command Center and immediately understand where to read, where to type, and what happens next.
- The transcript is visually primary.
- The number of simultaneously visible “decision zones” drops from three-plus rails to one main action area.

### Phase 3: Add first-run onboarding for empty states

Goal: turn blank states into guided setup.

1. Leads page:
   replace the empty queue with a first-run setup card offering “Add lead”, “Import CSV”, and “Create a sample lead”.
2. Lead Studio:
   when no lead exists, swap the drafting UI for a short setup flow instead of showing inactive draft panels.
3. Command Center:
   show a first-message starter with one or two recommended actions based on missing setup.
4. Workspace:
   distinguish between “no data yet” and “no results for current filters”.

Success criteria:
- A brand-new account can complete one meaningful workflow without guessing.
- Every empty state has a single primary CTA and one secondary CTA at most.

### Phase 4: Reduce card density and sharpen hierarchy

Goal: keep the visual style while lowering cognitive load.

1. Standardize card roles:
   summary, queue item, detail, recommendation, utility.
2. Reduce the number of panels visible above the fold on dashboard and workspace.
3. Reserve the bright orange fill for one primary action per section.
4. Cut repeated metadata lines and duplicate recommendation cards.
5. Increase contrast and size for actionable text; decrease emphasis on low-value labels.

Success criteria:
- The eye lands on one primary action per section.
- Side rails support the task instead of competing with it.
- Users can scan state changes without reading every card.

## Recommended Execution Order

1. Shell + mobile responsiveness
2. Command Center restructure
3. Empty-state onboarding
4. Dashboard/workspace density cleanup
5. Final copy pass and spacing polish

## Notes For Implementation

- Do not throw away the current brand system. The visual direction is good; the problem is hierarchy and workflow structure.
- Start with layout and interaction model changes before theme tweaks.
- Re-test on mobile after every shell change; the current issues are much more severe there than on desktop.
