# CLI Anything: RealEstateAgent AI

This package exposes the existing RealEstateAgent AI backend as an installable,
agent-friendly CLI with both one-shot subcommands and a default REPL.

The harness talks to the real FastAPI backend at `http://127.0.0.1:8000/api`
by default. It does not reimplement the app's business logic.

## Install

```powershell
cd C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\agent-harness
pip install -e .
```

## Quick start

```powershell
cli-anything-realestateagent-ai auth login --email riz@northstarrealty.ai --password Password123!
cli-anything-realestateagent-ai health
cli-anything-realestateagent-ai leads list
cli-anything-realestateagent-ai assistant ask "What's on this page?" --context-json "{\"route\": \"/workspace\", \"page_context\": {\"page_key\": \"workspace\", \"page_title\": \"Workspace\", \"visible_text\": [\"Listing draft\"]}}"
```

Run the command with no subcommand to enter the REPL:

```powershell
cli-anything-realestateagent-ai
```

## Command groups

- `auth`: login/logout/session inspection
- `health`: backend healthcheck
- `assistant`: session creation, chat turns, active-run inspection, run decisions
- `leads`: list and inspect CRM leads
- `listings`: list and inspect listings
- `tasks`: list, inspect, create, and update tasks
- `downloads`: list downloads, inspect metadata, fetch files, attach to drafts
- `mail`: inspect provider status, messages, and drafts

## State

The CLI stores auth and assistant session state in a local JSON session file:

- default: `%USERPROFILE%\\.cli-anything-realestateagent-ai\\session.json`
- override: `--session-file` or `REA_CLI_SESSION_FILE`

Session saves use locked writes to avoid corruption from concurrent agents.

## JSON mode

Use `--json` before the command group for machine-readable output:

```powershell
cli-anything-realestateagent-ai --json leads list
cli-anything-realestateagent-ai --json assistant ask "Handle this lead" --route /leads/1 --entity-type lead --entity-id 1
```
