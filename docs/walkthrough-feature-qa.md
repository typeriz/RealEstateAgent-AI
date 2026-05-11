# Property Walkthrough Gaussian Splat Creator QA

Date: 2026-05-11

## Backend Startup Status

- Status: pass.
- Command verified: `PYTHONPATH=. SEED_DEMO_DATA=false /tmp/rea-test-venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- Health check: `GET /api/health` returned `{"status":"ok"}`.
- The earlier startup concern appears to have been a logging/readiness-observation issue in the terminal session. The app reached health readiness even when uvicorn did not promptly print an additional startup-complete line in captured output.

## Database And Migration Status

- Alembic revision: `7`.
- Verified tables:
  - `property_walkthroughs`
  - `walkthrough_processing_jobs`
  - `walkthrough_assets`
- The walkthrough tables were applied cleanly against the dev PostgreSQL database.
- ManagedDownload-backed assets were verified for walkthrough source videos, manual splat assets, frame archives, thumbnails, and viewer config records.

## API Route Smoke Results

- Status: pass.
- Verified authenticated routes:
  - `POST /api/walkthroughs`
  - `POST /api/walkthroughs/{id}/video`
  - `POST /api/walkthroughs/{id}/process`
  - `GET /api/walkthroughs/{id}`
  - `GET /api/walkthroughs/{id}/assets`
  - `POST /api/walkthroughs/{id}/splat-asset`
  - `GET /api/walkthroughs/{id}/viewer`
  - `POST /api/walkthroughs/{id}/attach`
  - `POST /api/walkthroughs/{id}/marketing-copy`
  - `POST /api/walkthroughs/{id}/share-link`
- Verified public routes:
  - `GET /api/walkthroughs/shared/{token}/viewer`
  - `GET /api/walkthroughs/shared/{token}/assets/{asset_id}/file`
- Invalid video and invalid splat uploads returned clear `400` responses.
- Default processing state correctly returns `processor_not_configured` with `processing_disabled`.
- With processing enabled and `ffmpeg` available, frames and a thumbnail were extracted, then the job correctly moved to `processor_not_configured` because no Gaussian Splat processor is configured.
- No raw filesystem paths were found in API payloads checked during smoke tests.

## Browser QA Results

- Status: pass.
- Browser route tested: `/listings/{id}` on a fresh listing.
- Verified UI:
  - Walkthrough panel renders in listing detail.
  - Record, upload, manual splat, process, viewer, listing copy, social caption, share link, and download actions render.
  - Capture guidance is visible: move slowly, cover every room, avoid rapid turns, capture multiple angles, keep lighting stable.
  - Invalid video upload shows a friendly validation error.
  - Valid MP4 upload shows a preview.
  - Double-clicking submit issued one process request in the browser smoke.
  - Disabled processor state clearly explains that the video was saved and processing is not configured.
  - Invalid splat upload is rejected.
  - Manual `.ksplat` upload marks the walkthrough ready.
  - Viewer opens and falls back to the source video for the intentionally minimal test `.ksplat`.
  - Share route `/walkthroughs/tour/{token}` loads public viewer-safe content.
  - Downloads page shows the walkthrough video and manual splat asset.
- No raw filesystem paths appeared in rendered browser text.

## Assistant Tool QA Results

- Status: pass.
- Verified tools:
  - `listWalkthroughs`
  - `getWalkthroughStatus`
  - `getWalkthroughAssets`
  - `createWalkthroughProcessingJob`
  - `attachWalkthroughToListing`
  - `generateWalkthroughMarketingCopy`
  - `createWalkthroughShareLink`
- Verified assistant routing for: “Send me the walkthrough link for walkthrough {id}.”
- Tool payloads expose managed IDs, metadata, controlled app/API URLs, and share URLs only.
- No raw filesystem paths were found in assistant tool payloads.

## Bugs Found And Fixed

- Fixed stale processing-job serialization after background/direct processing by forcing the latest job query to refresh from the database.
- Fixed repeated process submissions so the same source video reuses an existing in-flight, ready, or still-unconfigured job instead of creating duplicate job rows.
- Added assistant share-link support through the existing controlled share-token flow.
- Cleaned walkthrough route/service issues found during the QA pass, including public asset serving and upload temp cleanup.
- Added regression coverage for ffmpeg-missing behavior, frame-extraction-to-processor-not-configured behavior, duplicate process click reuse, manual splat upload, share links, and assistant tool metadata.

## Security And Trust Check

- Upload type validation is active for video and splat assets.
- Size validation uses `WALKTHROUGH_MAX_VIDEO_SIZE_MB`.
- Authenticated asset access uses managed download IDs and app-controlled file routes.
- Public share access is limited to the shared walkthrough token and viewer-safe asset route.
- Team scoping is covered by backend tests.
- Checked API, browser text, and assistant payloads for raw path markers; none were found.

## Performance And UX Check

- The Gaussian Splat renderer package is loaded dynamically by the viewer only when a viewer asset is opened.
- Listing detail and Listing Creator surfaces render without loading a splat scene up front.
- Browser upload/process polling behaved normally during smoke testing.
- Double-click process behavior is guarded in both observed browser behavior and backend service logic.
- Viewer failure for an invalid/minimal `.ksplat` falls back to the original video instead of crashing the app.

## Verification Commands

- `PYTHONPATH=backend /tmp/rea-test-venv/bin/python -m pytest -s -q backend/tests/test_property_walkthroughs.py`
- `PYTHONPATH=backend /tmp/rea-test-venv/bin/python -m pytest -s -q backend/tests/test_runtime_intent_routing.py`
- `npm test -- WalkthroughCreatorPanel.test.tsx app/listings/new/page.test.tsx`
- `npm run build`
- Playwright browser smoke against `http://localhost:3000` and `http://localhost:8000`.
- Backend health check: `GET http://localhost:8000/api/health`.

## Remaining Blockers Or Limitations

- No local or external Gaussian Splat training processor is configured in this environment. This is expected for v1 and correctly surfaces as `processor_not_configured`.
- The QA `.ksplat` fixture is intentionally minimal and not a real renderable splat; the successful expected behavior is viewer fallback to the original video.
- Share-link revocation was not verified because no revoke endpoint is currently exposed.

## Enablement Recommendation

Safe to keep enabled for v1 with the current defaults:

- `WALKTHROUGHS_ENABLED=true`
- `WALKTHROUGH_PROCESSING_ENABLED=false`
- `WALKTHROUGH_PROCESSOR=none`
- `WALKTHROUGH_MANUAL_SPLAT_UPLOAD_ENABLED=true`

Recommended next step: configure a real local or external Gaussian Splat processor in a worker-style environment, then run the same QA path with a real `.splat`, `.ksplat`, or `.ply` output.
