# Test Plan: cli-anything-realestateagent-ai

## Test Inventory Plan

- `test_core.py`: 8 unit tests planned
- `test_full_e2e.py`: 7 end-to-end tests planned

## Unit Test Plan

### `core/session.py`

- Functions to test:
  - `SessionState.from_dict`
  - `SessionState.to_dict`
  - `load_session_state`
  - `save_session_state`
  - locked JSON save behavior
- Edge cases:
  - missing session file
  - malformed JSON session file
  - overwriting an existing file without truncation artifacts
- Expected test count: 3

### `api.py`

- Functions to test:
  - `_normalize_base_url`
  - `_extract_error_message`
  - `APIClient._url`
  - `APIClient._headers`
- Edge cases:
  - `/api` already present
  - nested `detail` payloads
  - missing token
- Expected test count: 3

### `realestateagent_ai_cli.py`

- Functions and behaviors to test:
  - CLI help renders
  - `health` emits JSON via mocked client
  - `assistant ask` creates and persists a session through mocked API calls
- Edge cases:
  - no saved assistant session on first ask
  - saved session reused on next ask
- Expected test count: 2

## E2E Test Plan

The E2E suite will exercise the installed CLI against the real local backend.

- Real backend URL: `http://127.0.0.1:8000/api`
- Auth credentials default to the local seeded broker user:
  - email: `riz@northstarrealty.ai`
  - password: `Password123!`
- Output verification:
  - JSON decodes successfully
  - expected top-level keys exist
  - downloaded files exist and have non-zero size
  - assistant page-review flow returns page-review content instead of generic fallback

## Realistic Workflow Scenarios

### Workflow name: Broker morning inspection

- Simulates: a broker logging in, checking system health, then reviewing active leads and tasks
- Operations chained:
  1. login
  2. health check
  3. list leads
  4. list open tasks
- Verified:
  - auth token is accepted
  - JSON outputs decode and contain lead/task arrays

### Workflow name: Page-aware assistant review

- Simulates: an agent asking what matters on the current workspace page without the browser UI
- Operations chained:
  1. login
  2. run `assistant ask` with workspace-flavored `--context-json`
- Verified:
  - assistant session is created or reused
  - response contains assistant content
  - response includes either a structured page-review action/result or page-aware reply content

### Workflow name: Download retrieval and mail draft handoff

- Simulates: an operator finding a managed download, pulling a local copy, and attaching it to a draft
- Operations chained:
  1. list downloads
  2. fetch a file to disk
  3. create a mail draft
  4. optionally attach a managed download to the draft
- Verified:
  - file exists locally and size > 0
  - draft create returns a draft id
  - attach returns an updated draft payload

## Test Results

```text
============================= test session starts =============================
platform win32 -- Python 3.10.9, pytest-8.4.1, pluggy-1.6.0 -- C:\Users\umbor\AppData\Local\Programs\Python\Python310\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\umbor\Desktop\RealEstateAgent-ai\realestateagent-ai\agent-harness
plugins: anyio-4.12.1
collecting ... collected 15 items

cli_anything/realestateagent_ai/tests/test_core.py::test_normalize_base_url_adds_api_suffix PASSED [  6%]
cli_anything/realestateagent_ai/tests/test_core.py::test_extract_error_message_prefers_nested_detail PASSED [ 13%]
cli_anything/realestateagent_ai/tests/test_core.py::test_api_client_builds_auth_headers PASSED [ 20%]
cli_anything/realestateagent_ai/tests/test_core.py::test_session_state_roundtrip PASSED [ 26%]
cli_anything/realestateagent_ai/tests/test_core.py::test_load_session_state_handles_missing_file PASSED [ 33%]
cli_anything/realestateagent_ai/tests/test_core.py::test_load_session_state_handles_invalid_json PASSED [ 40%]
cli_anything/realestateagent_ai/tests/test_core.py::test_cli_health_json_uses_mocked_client PASSED [ 46%]
cli_anything/realestateagent_ai/tests/test_core.py::test_cli_assistant_ask_creates_and_persists_session PASSED [ 53%]
cli_anything/realestateagent_ai/tests/test_full_e2e.py::TestCLIRealEstateAgentAI::test_help PASSED [ 60%]
cli_anything/realestateagent_ai/tests/test_full_e2e.py::TestCLIRealEstateAgentAI::test_health_json PASSED [ 66%]
cli_anything/realestateagent_ai/tests/test_full_e2e.py::TestCLIRealEstateAgentAI::test_login_and_me PASSED [ 73%]
cli_anything/realestateagent_ai/tests/test_full_e2e.py::TestCLIRealEstateAgentAI::test_leads_and_tasks_json PASSED [ 80%]
cli_anything/realestateagent_ai/tests/test_full_e2e.py::TestCLIRealEstateAgentAI::test_downloads_list_and_fetch PASSED [ 86%]
cli_anything/realestateagent_ai/tests/test_full_e2e.py::TestCLIRealEstateAgentAI::test_assistant_page_review PASSED [ 93%]
cli_anything/realestateagent_ai/tests/test_full_e2e.py::TestCLIRealEstateAgentAI::test_mail_status_and_draft_roundtrip PASSED [100%]

============================= 15 passed in 8.73s ==============================
```

## Summary Statistics

- Total tests: 15
- Pass rate: 100%
- Execution time: 8.73 seconds

## Coverage Notes

- Covered:
  - session persistence and locked saves
  - base URL normalization and error extraction
  - installed CLI help and JSON output
  - live auth, leads, tasks, downloads, mail status, draft create/delete
  - page-aware assistant review against the running backend
- Not yet covered:
  - assistant streaming SSE path
  - assistant run decision commands against a live paused run
  - upload-based mail attachments and download-to-draft attach in E2E
