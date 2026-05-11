# Property Walkthrough Gaussian Splat Creator

This feature adds a job-based walkthrough pipeline for Listing Creator / Zillow Creator workflows. Agents can record or upload a walkthrough video, store it in managed app storage, create a processing job, extract reconstruction frames with `ffmpeg`, run local COLMAP/OpenSplat processing when explicitly configured, attach a real Gaussian Splat asset, and share a viewer-safe tour link.

The app does not fake splat generation. Safe default deployments keep local processing disabled and preserve the manual `.splat` / `.ksplat` / `.ply` upload fallback.

## How It Works

1. The frontend creates a `PropertyWalkthrough` draft through `/api/walkthroughs`.
2. A recorded or uploaded MP4/WebM/MOV file is posted to `/api/walkthroughs/{id}/video`.
3. The backend stores the video through `ManagedDownload` using the `walkthrough_video` category.
4. `/api/walkthroughs/{id}/process` creates a `WalkthroughProcessingJob`.
5. `ffmpeg` extracts sequential frames into `walkthrough_jobs/{job_id}/frames`.
6. If `WALKTHROUGH_PROCESSOR=local` and `WALKTHROUGH_LOCAL_PROCESSOR=opensplat`, COLMAP reconstructs camera poses and a sparse model.
7. OpenSplat receives the COLMAP project and writes a real `.ply` or `.splat` asset.
8. The generated asset is registered through `ManagedDownload`, a viewer config asset is created, and the walkthrough becomes `ready`.
9. If any tool is missing, the job records the precise state and keeps the source video / frame assets available.

## Status Lifecycle

Supported statuses:

- `draft`
- `uploaded`
- `queued`
- `processing`
- `frames_extracted`
- `colmap_running`
- `colmap_complete`
- `splat_training`
- `splat_generated`
- `ready`
- `failed`
- `ffmpeg_missing`
- `colmap_missing`
- `opensplat_missing`
- `processor_not_configured`

`ready` is only used after a managed splat asset exists, either from local processing or manual upload.

## Configuration

Safe defaults:

```bash
WALKTHROUGHS_ENABLED=true
WALKTHROUGH_STORAGE_DIR=
WALKTHROUGH_MAX_VIDEO_SIZE_MB=250
WALKTHROUGH_FRAME_INTERVAL_SECONDS=2.0
WALKTHROUGH_MAX_FRAMES=300
WALKTHROUGH_PROCESSOR=none
WALKTHROUGH_PROCESSING_ENABLED=false
WALKTHROUGH_MANUAL_SPLAT_UPLOAD_ENABLED=true
WALKTHROUGH_LOCAL_PROCESSOR=opensplat
WALKTHROUGH_COLMAP_BINARY=colmap
WALKTHROUGH_OPEN_SPLAT_BINARY=opensplat
WALKTHROUGH_LOCAL_PROCESSOR_TIMEOUT_SECONDS=7200
WALKTHROUGH_LOCAL_PROCESSOR_MAX_FRAMES=300
WALKTHROUGH_LOCAL_PROCESSOR_OUTPUT_FORMAT=ply
WALKTHROUGH_CUDA_REQUIRED=false
WALKTHROUGH_LOCAL_PROCESSOR_COMMAND=
WALKTHROUGH_EXTERNAL_PROCESSOR_URL=
```

Enable the real local engine only on a machine with the required tools:

```bash
WALKTHROUGH_PROCESSING_ENABLED=true
WALKTHROUGH_PROCESSOR=local
WALKTHROUGH_LOCAL_PROCESSOR=opensplat
```

For the legacy frame-directory command adapter, set `WALKTHROUGH_LOCAL_PROCESSOR=custom_command` and provide `WALKTHROUGH_LOCAL_PROCESSOR_COMMAND`. That command receives `<frames_dir> <output_dir>` and must write a non-empty `.splat`, `.ksplat`, or `.ply` file.

## Processor Health

Use the authenticated API endpoint:

```bash
GET /api/walkthroughs/processor-health
```

Or run the local script:

```bash
backend/.venv/bin/python scripts/check_walkthrough_processor.py
```

Health statuses:

- `ready`
- `processor_disabled`
- `ffmpeg_missing`
- `colmap_missing`
- `opensplat_missing`
- `unsupported_platform`
- `unknown_error`

The frontend and assistant tools consume the same health payload and never receive raw job file paths.

## Installing The Local Toolchain

Install `ffmpeg` so the backend can extract JPEG frames from uploaded videos.

Install COLMAP and make sure `colmap` is available on `PATH`, or set `WALKTHROUGH_COLMAP_BINARY=/absolute/path/to/colmap`. The app runs COLMAP CLI steps equivalent to feature extraction, exhaustive matching, and mapping.

Install/build OpenSplat and make sure `opensplat` is available on `PATH`, or set `WALKTHROUGH_OPEN_SPLAT_BINARY=/absolute/path/to/opensplat`. OpenSplat accepts COLMAP projects containing images, camera poses, and sparse points and produces `.ply` or `.splat` scene files. Its README documents `./opensplat /path/to/project -o output.splat` and default `.ply` output behavior.

GPU acceleration is recommended but not mandatory for OpenSplat. Set `WALKTHROUGH_CUDA_REQUIRED=true` only when you want health checks to fail without CUDA.

### WSL/User-Space Install Verified On This Machine

On this WSL2 development machine, `sudo apt-get` was blocked by password prompts, so COLMAP and OpenSplat were installed without system package changes.

`ffmpeg` was already available:

```bash
ffmpeg -version
```

Install micromamba in user space:

```bash
mkdir -p ~/.local/bin ~/.local/rea-toolchains
curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest \
  | tar -xvj -C ~/.local/rea-toolchains bin/micromamba
ln -sf ~/.local/rea-toolchains/bin/micromamba ~/.local/bin/micromamba
```

Install a CPU COLMAP build:

```bash
MAMBA_ROOT_PREFIX=~/.local/rea-toolchains/micromamba \
  ~/.local/bin/micromamba create -y -n walkthrough-colmap-cpu \
  -c conda-forge 'colmap=4.0.4=cpu_hb4181e6_0'

MAMBA_ROOT_PREFIX=~/.local/rea-toolchains/micromamba \
  ~/.local/bin/micromamba install -y -n walkthrough-colmap-cpu \
  -c conda-forge 'libfaiss=1.9.0=*cpu*'
```

The CUDA COLMAP package installed but failed at runtime with missing shared libraries, so use the CPU binary unless a working CUDA build is installed:

```bash
WALKTHROUGH_COLMAP_BINARY=/home/raziz/.local/rea-toolchains/micromamba/envs/walkthrough-colmap-cpu/bin/colmap
```

Build OpenSplat v1.1.4 with conda-forge CPU LibTorch/OpenCV:

```bash
MAMBA_ROOT_PREFIX=~/.local/rea-toolchains/micromamba \
  ~/.local/bin/micromamba create -y -n walkthrough-opensplat \
  -c conda-forge cmake make pkg-config 'libtorch=2.10.0=*cpu*' libopencv git

git clone --depth 1 --branch v1.1.4 https://github.com/pierotofy/OpenSplat \
  ~/.local/rea-toolchains/src/OpenSplat

MAMBA_ROOT_PREFIX=~/.local/rea-toolchains/micromamba \
  ~/.local/bin/micromamba run -n walkthrough-opensplat cmake \
  -S ~/.local/rea-toolchains/src/OpenSplat \
  -B ~/.local/rea-toolchains/src/OpenSplat/build \
  -DCMAKE_BUILD_TYPE=Release \
  -DGPU_RUNTIME=CPU \
  -DCMAKE_PREFIX_PATH=~/.local/rea-toolchains/micromamba/envs/walkthrough-opensplat \
  -DOPENCV_DIR=~/.local/rea-toolchains/micromamba/envs/walkthrough-opensplat/lib/cmake/opencv4 \
  -DCMAKE_CXX_FLAGS=-I/home/raziz/.local/rea-toolchains/micromamba/envs/walkthrough-opensplat/include
```

With the current conda-forge LibTorch 2.10 headers, OpenSplat v1.1.4 also needed local source compatibility edits in the external OpenSplat checkout:

- `model.cpp` and `tensor_math.cpp`: use `at::linalg_vector_norm` from `<ATen/ops/linalg_vector_norm.h>`.
- `opensfm.cpp`: use `at::linalg_inv` from `<ATen/ops/linalg_inv.h>`.

Then build:

```bash
MAMBA_ROOT_PREFIX=~/.local/rea-toolchains/micromamba \
  ~/.local/bin/micromamba run -n walkthrough-opensplat cmake --build \
  ~/.local/rea-toolchains/src/OpenSplat/build -j2
```

Set the OpenSplat binary:

```bash
WALKTHROUGH_OPEN_SPLAT_BINARY=/home/raziz/.local/rea-toolchains/src/OpenSplat/build/opensplat
```

Verify readiness:

```bash
WALKTHROUGH_PROCESSING_ENABLED=true \
WALKTHROUGH_PROCESSOR=local \
WALKTHROUGH_LOCAL_PROCESSOR=opensplat \
WALKTHROUGH_COLMAP_BINARY=/home/raziz/.local/rea-toolchains/micromamba/envs/walkthrough-colmap-cpu/bin/colmap \
WALKTHROUGH_OPEN_SPLAT_BINARY=/home/raziz/.local/rea-toolchains/src/OpenSplat/build/opensplat \
backend/.venv/bin/python scripts/check_walkthrough_processor.py
```

Expected result:

```json
{"health":{"status":"ready","ffmpeg_available":true,"colmap_available":true,"opensplat_available":true}}
```

Run the real local smoke test:

```bash
WALKTHROUGH_PROCESSING_ENABLED=true \
WALKTHROUGH_PROCESSOR=local \
WALKTHROUGH_LOCAL_PROCESSOR=opensplat \
WALKTHROUGH_COLMAP_BINARY=/home/raziz/.local/rea-toolchains/micromamba/envs/walkthrough-colmap-cpu/bin/colmap \
WALKTHROUGH_OPEN_SPLAT_BINARY=/home/raziz/.local/rea-toolchains/src/OpenSplat/build/opensplat \
backend/.venv/bin/python scripts/run_walkthrough_processor_smoke.py \
  --opensplat-iters 20 \
  --max-frames 18 \
  --frame-interval-seconds 0.25 \
  --timeout-seconds 900
```

This smoke test generates a synthetic walkthrough video if no `--video` is supplied, runs the real app service path, and uses a temporary wrapper to pass `--cpu -n 20` to OpenSplat so the smoke can finish quickly. It still fails unless real COLMAP/OpenSplat output is produced and registered.

Verified result on this machine:

- processor health: `ready`
- source video duration: `3.0s` synthetic fixture
- extracted frames: `12`
- COLMAP registered images: `2`
- COLMAP sparse points: `457`
- generated asset: `splat.ply`
- generated asset size: `114,895 bytes`
- processing time: `7.2s`
- registered asset category: `walkthrough_splat`
- final walkthrough status: `ready`
- quality estimate: `poor` for the synthetic fixture, which is expected because it is short and sparse

COLMAP 4.0 uses `FeatureExtraction.use_gpu` / `FeatureMatching.use_gpu`; older versions may use `SiftExtraction.use_gpu` / `SiftMatching.use_gpu`. The app inspects installed COLMAP command help and chooses the supported options. CPU-only COLMAP builds are run with GPU flags off even when WSL can see an NVIDIA GPU.

## Real Property Video Smoke Test

No real property walkthrough fixture is checked into the repo. To test production readiness with an actual listing video, use a 30-90 second MP4/WebM/MOV captured in bright, steady conditions:

```bash
WALKTHROUGH_PROCESSING_ENABLED=true \
WALKTHROUGH_PROCESSOR=local \
WALKTHROUGH_LOCAL_PROCESSOR=opensplat \
WALKTHROUGH_COLMAP_BINARY=/home/raziz/.local/rea-toolchains/micromamba/envs/walkthrough-colmap-cpu/bin/colmap \
WALKTHROUGH_OPEN_SPLAT_BINARY=/home/raziz/.local/rea-toolchains/src/OpenSplat/build/opensplat \
backend/.venv/bin/python scripts/run_walkthrough_processor_smoke.py \
  --video /absolute/path/to/property-walkthrough.mp4 \
  --opensplat-iters 2000 \
  --max-frames 120 \
  --frame-interval-seconds 0.75 \
  --timeout-seconds 7200
```

Record the result from the script output:

- source video duration
- extracted frame count
- registered image count
- sparse point count
- generated asset size
- processing time
- final status
- quality estimate
- viewer/share route behavior

For a real listing package test, open the app, create a share link, and verify `/walkthroughs/tour/{token}` shows either the splat viewer or a clear source-video fallback. A ready job with a poor quality estimate is still truthful: inspect the viewer before using it in client-facing marketing.

## Capture Tips For Agents

Good capture usually matters more than processor tuning:

- Move slowly and keep the camera steady.
- Walk a smooth path with overlap between rooms.
- Pause briefly at room entrances and corners.
- Keep lighting bright and consistent.
- Avoid rapid turns, motion blur, dark rooms, mirrors, glossy surfaces, blank white walls, and windows pointed directly into bright daylight.
- Prefer landscape orientation for the current viewer.
- Keep test videos under 90 seconds until the local processor is tuned for longer jobs.

Common bad patterns:

- Fast phone pans from room to room.
- Very short clips with too few overlapping frames.
- Dark hallways followed by bright windows.
- Large blank walls or reflective kitchens with few stable visual features.
- Walking too close to surfaces so COLMAP cannot triangulate room geometry.

## Quality Metrics And Estimates

Processing responses include a `metrics` payload on `processing_job`, plus a lightweight `quality_estimate` of `good`, `fair`, `poor`, or `unknown`.

Key metrics:

- `source_video_duration_seconds`: duration detected by `ffprobe` when available.
- `extracted_frame_count`: frames prepared for COLMAP.
- `frame_interval_seconds`: extraction interval.
- `colmap_registered_images`: images accepted into the sparse reconstruction.
- `colmap_sparse_points`: sparse 3D points reconstructed by COLMAP.
- `splat_output_size_bytes`: generated `.ply` / `.splat` size.
- `processing_duration_seconds`: backend processing time.
- `viewer_asset_format`: generated or uploaded asset format.

Interpretation:

- `good`: enough extracted frames, many registered images, a meaningful sparse point cloud, and a substantial splat output.
- `fair`: usable but worth previewing carefully before client sharing.
- `poor`: generated, but likely incomplete; recapture slower with more overlap.
- `unknown`: manual upload or missing reconstruction metrics; inspect the viewer directly.

These estimates are intentionally conservative and should not be treated as a visual guarantee.

## Viewer Troubleshooting

Supported viewer asset formats are `.splat`, `.ksplat`, and `.ply`, but browser rendering can still fail because of WebGL support, asset size, library compatibility, or mobile memory pressure.

If the generated asset is ready but does not render:

- The UI shows a clear fallback message instead of a blank viewer.
- If a source video exists, the viewer falls back to that video.
- The share route exposes only viewer-safe managed asset URLs.
- The job remains truthful; it does not claim visual quality from a failed browser render.

If `.ply` loading is unreliable for a target browser, keep using the video fallback or upload a converted `.ksplat` asset. A future converter can prefer `.ksplat` for faster loading, but this implementation does not fake conversion.

## Local Pipeline Layout

The processor uses a server-side job directory:

```text
walkthrough_jobs/{job_id}/
  source/
  frames/
    frame_000001.jpg
    frame_000002.jpg
  colmap/
    images/
    database.db
    sparse/
  splat/
    splat.ply
  logs/
    colmap_feature_extractor.log
    colmap_exhaustive_matcher.log
    colmap_mapper.log
    opensplat.log
```

Only managed download IDs and controlled URLs leave the backend.

## Manual Splat Upload

Manual upload supports:

- `.splat`
- `.ksplat`
- `.ply`

This path remains enabled by default so teams can validate the viewer, share links, and marketing workflow with assets generated by external tools while local processing is being installed or tuned.

## Storage And Security

All durable files are registered in `ManagedDownload`; frontend and assistant tools receive managed IDs and controlled URLs only.

Registered categories include:

- `walkthrough_video`
- `walkthrough_frame_set`
- `walkthrough_thumbnail`
- `walkthrough_splat`
- `walkthrough_viewer_config`

Share links use random expiring tokens and only expose viewer-safe assets for the matching walkthrough.

## Licensing Notes

OpenSplat is the preferred local processor for this app. Its README documents AGPLv3 licensing; review license obligations before commercial deployment.

Do not vendor or silently enable the original Graphdeco INRIA reference implementation for production use without explicit commercial license approval. The `graphdeco_reference_dev` mode is intentionally reported as unsupported.

## Known Limitations

- The current implementation uses FastAPI background tasks, not a durable worker queue.
- COLMAP/OpenSplat runs can be slow and resource-heavy for long videos.
- The viewer can fall back to the original video if browser WebGL support or asset format support is insufficient.
- External processor dispatch is still a configured adapter path, not an implemented hosted service client.
