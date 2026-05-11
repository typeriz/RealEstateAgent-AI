#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, BACKEND.as_posix())

from PIL import Image, ImageDraw  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import SessionLocal, initialize_database  # noqa: E402
from app.models.property_walkthrough import PropertyWalkthrough  # noqa: E402
from app.services.gaussian_splat_processors import get_walkthrough_processor_health  # noqa: E402
from app.services.walkthroughs import (  # noqa: E402
    attach_video_to_walkthrough,
    create_property_walkthrough,
    create_walkthrough_processing_job,
    run_walkthrough_processing_job,
    serialize_walkthrough,
)


def _truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _project(point: tuple[float, float, float], camera_x: float, width: int, height: int) -> tuple[int, int, float] | None:
    x, y, z = point
    x -= camera_x
    z += 5.0
    if z <= 0.2:
        return None
    focal = width * 0.9
    px = int(width / 2 + focal * x / z)
    py = int(height / 2 - focal * y / z)
    if -20 <= px <= width + 20 and -20 <= py <= height + 20:
        return px, py, z
    return None


def _generate_frames(frames_dir: Path, *, frame_count: int = 18, width: int = 640, height: int = 420) -> None:
    rng = random.Random(42)
    points: list[tuple[float, float, float, tuple[int, int, int], int]] = []
    for _ in range(900):
        x = rng.uniform(-2.8, 2.8)
        y = rng.uniform(-1.6, 1.6)
        z = rng.uniform(0.2, 4.5)
        color = (rng.randrange(40, 245), rng.randrange(40, 245), rng.randrange(40, 245))
        radius = rng.randrange(2, 5)
        points.append((x, y, z, color, radius))
    frames_dir.mkdir(parents=True, exist_ok=True)
    for index in range(frame_count):
        camera_x = -0.45 + 0.9 * (index / max(frame_count - 1, 1))
        image = Image.new("RGB", (width, height), (232, 229, 221))
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, height * 0.62, width, height), fill=(185, 181, 171))
        draw.rectangle((0, 0, width, height * 0.62), outline=(104, 97, 86), width=2)
        for x, y, z, color, radius in sorted(points, key=lambda item: item[2], reverse=True):
            projected = _project((x, y, z), camera_x, width, height)
            if not projected:
                continue
            px, py, depth = projected
            scaled = max(1, int(radius * (5.0 / depth)))
            draw.ellipse((px - scaled, py - scaled, px + scaled, py + scaled), fill=color)
            draw.line((px - scaled - 1, py, px + scaled + 1, py), fill=(20, 20, 20))
            draw.line((px, py - scaled - 1, px, py + scaled + 1), fill=(20, 20, 20))
        image.save(frames_dir / f"frame_{index + 1:06d}.jpg", quality=94)


def _create_video(video_path: Path, *, ffmpeg_binary: str, keep_frames: bool) -> None:
    frames_root = video_path.parent / "source_frames"
    _generate_frames(frames_root)
    command = [
        ffmpeg_binary,
        "-y",
        "-framerate",
        "6",
        "-i",
        (frames_root / "frame_%06d.jpg").as_posix(),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        video_path.as_posix(),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False, timeout=120)
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout or "ffmpeg failed to create smoke video").strip())
    if not keep_frames:
        shutil.rmtree(frames_root, ignore_errors=True)


def _make_opensplat_smoke_wrapper(temp_dir: Path, opensplat_binary: str, iterations: int) -> Path:
    wrapper = temp_dir / "opensplat-smoke"
    wrapper.write_text(
        "\n".join(
            [
                "#!/usr/bin/env bash",
                "set -euo pipefail",
                'case "${1:-}" in',
                '  -h|--help|--version) exec "$OPENSPLAT_REAL_BINARY" "$@" ;;',
                "esac",
                'exec "$OPENSPLAT_REAL_BINARY" "$@" --cpu -n "$OPENSPLAT_SMOKE_ITERS"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    os.environ["OPENSPLAT_REAL_BINARY"] = opensplat_binary
    os.environ["OPENSPLAT_SMOKE_ITERS"] = str(iterations)
    return wrapper


def _configure_runtime(args: argparse.Namespace, temp_dir: Path) -> None:
    processor_dir = temp_dir / "processor"
    processor_dir.mkdir(parents=True, exist_ok=True)
    settings.walkthrough_processing_enabled = True
    settings.walkthrough_processor = "local"
    settings.walkthrough_local_processor = "opensplat"
    settings.walkthrough_colmap_binary = args.colmap_binary or settings.walkthrough_colmap_binary
    settings.walkthrough_open_splat_binary = args.opensplat_binary or settings.walkthrough_open_splat_binary
    if args.opensplat_iters:
        settings.walkthrough_open_splat_binary = _make_opensplat_smoke_wrapper(
            processor_dir,
            settings.walkthrough_open_splat_binary,
            args.opensplat_iters,
        ).as_posix()
    settings.walkthrough_frame_interval_seconds = args.frame_interval_seconds
    settings.walkthrough_max_frames = args.max_frames
    settings.walkthrough_local_processor_max_frames = args.max_frames
    settings.walkthrough_local_processor_timeout_seconds = args.timeout_seconds
    settings.walkthrough_local_processor_output_format = "ply"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a local walkthrough processor smoke test.")
    parser.add_argument("--video", help="Existing MP4/WebM/MOV file to process. A synthetic fixture is generated when omitted.")
    parser.add_argument("--colmap-binary", default=os.getenv("WALKTHROUGH_COLMAP_BINARY"))
    parser.add_argument("--opensplat-binary", default=os.getenv("WALKTHROUGH_OPEN_SPLAT_BINARY"))
    parser.add_argument("--opensplat-iters", type=int, default=int(os.getenv("WALKTHROUGH_OPEN_SPLAT_SMOKE_ITERS", "20")))
    parser.add_argument("--frame-interval-seconds", type=float, default=float(os.getenv("WALKTHROUGH_FRAME_INTERVAL_SECONDS", "0.25")))
    parser.add_argument("--max-frames", type=int, default=int(os.getenv("WALKTHROUGH_LOCAL_PROCESSOR_MAX_FRAMES", "18")))
    parser.add_argument("--timeout-seconds", type=int, default=int(os.getenv("WALKTHROUGH_LOCAL_PROCESSOR_TIMEOUT_SECONDS", "900")))
    parser.add_argument("--keep-temp", action="store_true")
    parser.add_argument("--skip-db-migrations", action="store_true")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="walkthrough-smoke-") as temp:
        temp_dir = Path(temp)
        _configure_runtime(args, temp_dir)
        health = get_walkthrough_processor_health().to_dict()
        print("processor_health:", health)
        if health["status"] != "ready":
            print("processor is not ready; aborting smoke before creating a walkthrough")
            return 2

        if not args.skip_db_migrations:
            initialize_database()

        fixture_dir = temp_dir / "fixture"
        upload_dir = temp_dir / "upload"
        fixture_dir.mkdir(parents=True, exist_ok=True)
        upload_dir.mkdir(parents=True, exist_ok=True)
        source_video = Path(args.video).expanduser().resolve() if args.video else fixture_dir / "synthetic-walkthrough.mp4"
        if not args.video:
            ffmpeg_binary = shutil.which("ffmpeg")
            if not ffmpeg_binary:
                raise RuntimeError("ffmpeg is required to generate the synthetic smoke video")
            _create_video(source_video, ffmpeg_binary=ffmpeg_binary, keep_frames=args.keep_temp)
        if not source_video.exists():
            raise RuntimeError(f"Video file does not exist: {source_video}")

        upload_copy = upload_dir / source_video.name
        shutil.copyfile(source_video, upload_copy)

        with SessionLocal() as db:
            walkthrough = create_property_walkthrough(
                db,
                team_id=None,
                user_id=None,
                title="Local processor smoke walkthrough",
                property_address="Synthetic processor readiness scene",
            )
            walkthrough = attach_video_to_walkthrough(
                db,
                walkthrough=walkthrough,
                temp_path=upload_copy,
                filename=upload_copy.name,
                mime_type="video/mp4",
            )
            job = create_walkthrough_processing_job(db, walkthrough=walkthrough)
            walkthrough_id = walkthrough.id
            print("job_id:", job.id)

        run_walkthrough_processing_job(job.id)

        with SessionLocal() as db:
            walkthrough = db.query(PropertyWalkthrough).filter(PropertyWalkthrough.id == walkthrough_id).first()
            if walkthrough is None:
                raise RuntimeError(f"Walkthrough disappeared after processing: {walkthrough_id}")
            payload = serialize_walkthrough(db, walkthrough)
            print("final_status:", payload["status"])
            print("processing_job:", payload["processing_job"])
            print(
                "assets:",
                [
                    {
                        "id": asset["id"],
                        "type": asset["asset_type"],
                        "filename": asset["filename"],
                        "managed_download_id": asset["managed_download_id"],
                        "size_bytes": asset["size_bytes"],
                    }
                    for asset in payload["assets"]
                ],
            )
            return 0 if payload["status"] == "ready" else 3


if __name__ == "__main__":
    raise SystemExit(main())
