# Octopus Codex Install Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Codex-discoverable skill that installs Claude Octopus from scratch for Codex users, wires Octopus skills into Codex automatically, and provides first-use and repair guidance.

**Architecture:** Create a single new skill folder under `C:\Users\umbor\.codex\skills\octopus-codex-install` with one idempotent PowerShell setup script, concise troubleshooting references, and a short procedural `SKILL.md`. Use the existing `skill-creator` scaffolding utilities for structure and validation, then verify both the skill metadata and the setup script behavior with real commands.

**Tech Stack:** Markdown, PowerShell, Python utility scripts from `skill-creator`, Git, local filesystem links/copies.

---

### Task 1: Scaffold The Skill Folder

**Files:**
- Create: `C:\Users\umbor\.codex\skills\octopus-codex-install\SKILL.md`
- Create: `C:\Users\umbor\.codex\skills\octopus-codex-install\agents\openai.yaml`
- Create: `C:\Users\umbor\.codex\skills\octopus-codex-install\scripts\`
- Create: `C:\Users\umbor\.codex\skills\octopus-codex-install\references\`
- Modify: `C:\Users\umbor\.codex\skills\octopus-codex-install\SKILL.md`

- [ ] **Step 1: Initialize the skill with the existing scaffold utility**

Run:

```powershell
python "C:\Users\umbor\.codex\skills\.system\skill-creator\scripts\init_skill.py" `
  octopus-codex-install `
  --path "C:\Users\umbor\.codex\skills" `
  --resources scripts,references `
  --interface display_name="Octopus Codex Install" `
  --interface short_description="Install and wire Claude Octopus for Codex" `
  --interface default_prompt="Use $octopus-codex-install to install Claude Octopus into this Codex environment and verify the wiring."
```

Expected: The skill directory, `SKILL.md`, `agents/openai.yaml`, `scripts/`, and `references/` are created.

- [ ] **Step 2: Verify the scaffold exists and is empty enough to customize**

Run:

```powershell
Get-ChildItem "C:\Users\umbor\.codex\skills\octopus-codex-install" -Recurse | Select-Object FullName
```

Expected: Only the new scaffolded files and directories exist.

### Task 2: Replace Template Content With Real Skill Instructions

**Files:**
- Modify: `C:\Users\umbor\.codex\skills\octopus-codex-install\SKILL.md`
- Create: `C:\Users\umbor\.codex\skills\octopus-codex-install\references\install-and-usage.md`
- Create: `C:\Users\umbor\.codex\skills\octopus-codex-install\references\troubleshooting.md`

- [ ] **Step 1: Write the real skill frontmatter and procedural body**

Content requirements:

```text
- Clear trigger description for fresh Codex install, repair, and readiness checks.
- Explicit instruction to run the setup script first for standard installs.
- Manual fallback flow for blocked symlink or unexpected path states.
- Short first-use section pointing to the key Octopus entry points relevant to Codex.
```

- [ ] **Step 2: Add concise install and usage reference notes**

Content requirements:

```text
- Upstream Codex install snippet.
- Notes about Octopus skill discovery expectations in Codex.
- High-signal first-use commands and what each is for.
```

- [ ] **Step 3: Add troubleshooting reference notes**

Content requirements:

```text
- Missing codex binary.
- Missing git binary.
- Existing unexpected install directory.
- Symlink failure fallback.
- Optional provider CLI status versus required readiness.
```

### Task 3: Implement The Idempotent PowerShell Setup Script

**Files:**
- Create: `C:\Users\umbor\.codex\skills\octopus-codex-install\scripts\setup_octopus_for_codex.ps1`

- [ ] **Step 1: Write the failing execution test by running a dry-run expectation against a missing script**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Users\umbor\.codex\skills\octopus-codex-install\scripts\setup_octopus_for_codex.ps1" -DryRun
```

Expected: FAIL because the script does not exist or has no implementation yet.

- [ ] **Step 2: Implement the script with safe parameters and helper functions**

Behavior requirements:

```text
- Parameters: InstallRoot, RepoUrl, ForceUpdate, DryRun.
- Check required commands: git and codex.
- Resolve stable Octopus clone path under the chosen install root.
- Clone if missing; optionally update when ForceUpdate is set.
- Verify required upstream paths exist.
- Create or repair Codex-visible skill wiring.
- Prefer symlink creation, then fall back to copy with explicit reporting.
- Print status and next steps.
- Exit non-zero on required failures.
```

- [ ] **Step 3: Run the script in dry-run mode and verify the status output**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Users\umbor\.codex\skills\octopus-codex-install\scripts\setup_octopus_for_codex.ps1" -DryRun
```

Expected: PASS with a readable summary of detected prerequisites, target paths, and planned actions.

### Task 4: Validate The Skill And Smoke-Test Real Behavior

**Files:**
- Modify: `C:\Users\umbor\.codex\skills\octopus-codex-install\agents\openai.yaml` if validation or wording needs adjustment

- [ ] **Step 1: Run the skill validator**

Run:

```powershell
python "C:\Users\umbor\.codex\skills\.system\skill-creator\scripts\quick_validate.py" "C:\Users\umbor\.codex\skills\octopus-codex-install"
```

Expected: PASS with `Skill is valid!`

- [ ] **Step 2: Execute the setup script against the intended local path**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Users\umbor\.codex\skills\octopus-codex-install\scripts\setup_octopus_for_codex.ps1"
```

Expected: PASS with clone-or-reuse behavior, wiring creation or repair, and a final status summary.

- [ ] **Step 3: Re-run the setup script to verify idempotence**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File "C:\Users\umbor\.codex\skills\octopus-codex-install\scripts\setup_octopus_for_codex.ps1"
```

Expected: PASS without duplicate installs or destructive rewrites.

- [ ] **Step 4: Verify the resulting skill content is discoverable and the references exist**

Run:

```powershell
Get-ChildItem "C:\Users\umbor\.codex\skills\octopus-codex-install" -Recurse | Select-Object FullName
```

Expected: The skill contains the final script, references, `SKILL.md`, and `agents/openai.yaml`.
