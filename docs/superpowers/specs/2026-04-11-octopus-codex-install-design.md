---
title: Octopus Codex Install Skill Design
date: 2026-04-11
---

# Octopus Codex Install Skill Design

## Goal

Create a Codex skill that installs Claude Octopus from scratch for Codex users, performs Codex-side setup checks and wiring automatically, and gives Codex a reliable first-use workflow for Octopus in a local environment.

## Scope

The skill covers:

- Fresh install of the `nyldn/claude-octopus` repository into a stable local path.
- Verification of Codex-side prerequisites that materially affect Octopus usage.
- Automatic wiring so Octopus skills are visible from Codex's discoverable skill location.
- Verification of the installed repo layout and Codex-facing manifest.
- First-use guidance for the main Octopus entry points relevant to Codex users.
- Manual repair guidance when automation cannot safely finish.

The skill does not cover:

- General Octopus feature documentation beyond first-use entry points.
- Full provider onboarding for every optional provider.
- IDE-specific MCP setup for Cursor, VS Code, or Zed.
- Reimplementation of Octopus's own orchestration features.

## Users And Trigger Conditions

Use the skill when Codex needs to:

- Install Claude Octopus into a Codex environment for the first time.
- Repair or re-run Codex-visible skill wiring for an existing Octopus clone.
- Verify whether a Codex machine is ready to use Octopus commands and skills.

Do not use it when:

- The task is to use Octopus inside a non-Codex IDE via MCP.
- The user wants a general review of the Octopus codebase.
- The user needs one specific Octopus workflow explained without local installation.

## Architecture

The skill consists of three parts:

1. `SKILL.md`
   Explains when to use the skill, expected install layout, safe rerun behavior, and when to switch from scripted setup to manual troubleshooting.

2. `scripts/setup_octopus_for_codex.ps1`
   Performs the repetitive installation and repair steps. It is the primary automation surface for Codex-side setup.

3. `references/`
   Stores concise, high-signal reference material extracted from the Octopus repo for troubleshooting and first-use guidance.

## File Layout

Target skill folder:

`C:\Users\umbor\.codex\skills\octopus-codex-install`

Planned contents:

- `SKILL.md`
- `agents/openai.yaml`
- `scripts/setup_octopus_for_codex.ps1`
- `references/install-and-usage.md`
- `references/troubleshooting.md`

## Setup Script Behavior

The PowerShell setup script is idempotent and should repair drift without creating duplicate installs.

### Inputs

- Optional install root for the Octopus clone.
- Optional force-update flag for existing clones.
- Optional dry-run flag for verification without changes.

### Checks

The script validates:

- `git` is installed and callable.
- `codex` is installed and callable.
- The target install directory is safe to use.
- The Octopus repo contains expected files such as `.codex-plugin/plugin.json`, `commands/`, and `bin/`.

The script reports optional provider tooling such as Gemini CLI as informational rather than required.

### Actions

The script:

- Clones `https://github.com/nyldn/claude-octopus.git` into a stable path if not already present.
- Updates the existing clone when explicitly requested.
- Creates or repairs the Codex-visible skill wiring from the Octopus skill source into the Codex skill discovery location.
- Verifies that the resulting linked or mirrored structure is readable from Codex.
- Prints a compact setup summary and next-step commands for first use.

### Safety Rules

The script must:

- Refuse to overwrite unexpected existing non-Octopus directories silently.
- Refuse to delete unrelated paths.
- Report every created or changed path explicitly.
- Exit non-zero when required setup steps fail.

## Codex Wiring Strategy

The skill will automate the Codex-side skill wiring described by the Octopus repository's Codex installation instructions.

Preferred wiring behavior:

- Clone Octopus into a stable local path under the user's home directory.
- Ensure Codex can discover Octopus skills from the installed repo's skill source.
- Use symlink-based wiring when supported because it is easier to repair and update.
- Fall back to a copied structure only if symlink creation is unavailable or blocked.

The skill documentation must explain which wiring mode was used and how to re-run repair safely.

## First-Use Workflow

After setup, the skill should direct Codex to:

- Confirm the Octopus install status.
- Surface the most relevant first commands and natural-language entry points.
- Explain the distinction between Codex skill usage and non-Codex MCP usage, so the user does not confuse Codex setup with Cursor-style integration.

First-use guidance should emphasize:

- Octopus's Codex install path.
- The `octopus` and `octo-compress` CLIs if they are available in the installed repo.
- High-signal workflows such as setup, discover, review, and quick routing.

## References

The reference material should be concise and include only:

- The Codex install snippet from the upstream README.
- The key first-use commands and usage patterns from `docs/COMMAND-REFERENCE.md`.
- Troubleshooting notes relevant to Codex installation and provider readiness.

The skill should not duplicate large sections of upstream documentation.

## Validation Plan

Validation must include:

1. Skill folder validation with the skill validator.
2. Script execution against the intended install path.
3. Verification that the Codex-side wiring exists and resolves to Octopus skill content.
4. Verification that rerunning the script does not duplicate or corrupt the install.
5. Review of generated `agents/openai.yaml` so the trigger text matches the skill scope.

## Open Decisions Already Resolved

- Scope: Codex-only install and first use.
- Installation mode: fresh from-scratch install supported.
- Automation level: hybrid skill with one setup script.
- Default destination: `C:\Users\umbor\.codex\skills` for the skill itself.

## Success Criteria

The skill is successful when:

- Codex can discover and use the new `octopus-codex-install` skill.
- The setup script can install or repair a fresh Octopus Codex setup without manual file editing.
- The skill clearly distinguishes required checks from optional provider enhancements.
- Re-running the script is safe and produces a clear status summary.
