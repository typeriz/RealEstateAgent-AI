from __future__ import annotations

import shlex
import shutil
import subprocess
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import BACKEND_DIR, settings


SUPPORTED_SPLAT_EXTENSIONS = {".splat", ".ksplat", ".ply"}
SUPPORTED_LOCAL_PROCESSORS = {"opensplat", "nerfstudio", "graphdeco_reference_dev", "custom_command"}


@dataclass(frozen=True)
class ProcessingResult:
    status: str
    asset_path: Path | None = None
    error_code: str | None = None
    error_message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProcessorHealth:
    status: str
    processing_enabled: bool
    processor: str
    local_processor: str
    ffmpeg_available: bool
    colmap_available: bool
    opensplat_available: bool
    storage_writable: bool
    cuda_available: bool
    cuda_required: bool
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "processing_enabled": self.processing_enabled,
            "processor": self.processor,
            "local_processor": self.local_processor,
            "ffmpeg_available": self.ffmpeg_available,
            "colmap_available": self.colmap_available,
            "opensplat_available": self.opensplat_available,
            "storage_writable": self.storage_writable,
            "cuda_available": self.cuda_available,
            "cuda_required": self.cuda_required,
            "message": self.message,
        }


@dataclass(frozen=True)
class ColmapResult:
    status: str
    project_dir: Path | None = None
    sparse_model_dir: Path | None = None
    error_code: str | None = None
    error_message: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def _configured_processor() -> str:
    return (settings.walkthrough_processor or "none").strip().lower()


def _configured_local_processor() -> str:
    return (settings.walkthrough_local_processor or "opensplat").strip().lower()


def _walkthrough_storage_root() -> Path:
    return Path(settings.walkthrough_storage_dir or (BACKEND_DIR / "walkthroughs")).resolve()


def _resolve_binary(configured: str | None) -> str | None:
    raw = (configured or "").strip()
    if not raw:
        return None
    parts = shlex.split(raw)
    if not parts:
        return None
    binary = parts[0]
    if "/" in binary or "\\" in binary:
        path = Path(binary).expanduser()
        return path.as_posix() if path.exists() and path.is_file() else None
    return shutil.which(binary)


def _binary_probe_succeeds(configured: str | None, probe_args: list[str], *, timeout_seconds: int = 5) -> bool:
    binary = _resolve_binary(configured)
    if not binary:
        return False
    try:
        completed = subprocess.run(
            [binary, *probe_args],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
        )
    except Exception:
        return False
    output = f"{completed.stdout or ''}\n{completed.stderr or ''}".lower()
    if "error while loading shared libraries" in output or "cannot open shared object file" in output:
        return False
    return completed.returncode == 0


def _storage_writable() -> bool:
    try:
        root = _walkthrough_storage_root()
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".processor-health"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def _cuda_available() -> bool:
    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        try:
            completed = subprocess.run(
                [nvidia_smi, "-L"],
                capture_output=True,
                text=True,
                check=False,
                timeout=5,
            )
            if completed.returncode == 0:
                return True
        except Exception:
            pass
    return bool(shutil.which("nvcc"))


def _colmap_supports_cuda(colmap_binary: str) -> bool:
    try:
        completed = subprocess.run(
            [colmap_binary, "-h"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except Exception:
        return False
    output = f"{completed.stdout or ''}\n{completed.stderr or ''}".lower()
    if "without cuda" in output:
        return False
    return "with cuda" in output


def _colmap_subcommand_help(colmap_binary: str, subcommand: str) -> str:
    try:
        completed = subprocess.run(
            [colmap_binary, subcommand, "-h"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except Exception:
        return ""
    return f"{completed.stdout or ''}\n{completed.stderr or ''}"


def _colmap_gpu_option(colmap_binary: str, subcommand: str, modern_option: str, legacy_option: str) -> str | None:
    help_text = _colmap_subcommand_help(colmap_binary, subcommand)
    if f"--{modern_option}" in help_text:
        return modern_option
    if f"--{legacy_option}" in help_text:
        return legacy_option
    return None


def _parse_colmap_analyzer_output(output: str) -> dict[str, Any]:
    patterns = {
        "colmap_registered_images": r"Registered images:\s*([0-9]+)",
        "colmap_registered_frames": r"Registered frames:\s*([0-9]+)",
        "colmap_sparse_points": r"Points:\s*([0-9]+)",
        "colmap_observations": r"Observations:\s*([0-9]+)",
        "colmap_mean_track_length": r"Mean track length:\s*([0-9.]+)",
        "colmap_mean_observations_per_image": r"Mean observations per image:\s*([0-9.]+)",
        "colmap_mean_reprojection_error_px": r"Mean reprojection error:\s*([0-9.]+)px",
    }
    parsed: dict[str, Any] = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, output, flags=re.IGNORECASE)
        if not match:
            continue
        raw = match.group(1)
        parsed[key] = float(raw) if "." in raw else int(raw)
    return parsed


def _analyze_colmap_model(colmap_binary: str, sparse_model: Path, logs_dir: Path, timeout_seconds: int) -> dict[str, Any]:
    command = [colmap_binary, "model_analyzer", "--path", sparse_model.as_posix()]
    try:
        completed = _run_logged_command(
            command,
            label="colmap_model_analyzer",
            log_path=logs_dir / "colmap_model_analyzer.log",
            timeout_seconds=min(timeout_seconds, 120),
        )
    except subprocess.TimeoutExpired:
        return {"colmap_analyzer_warning": "COLMAP model analysis timed out."}
    if completed.returncode != 0:
        return {"colmap_analyzer_warning": "COLMAP model analysis did not complete."}
    return _parse_colmap_analyzer_output(f"{completed.stdout or ''}\n{completed.stderr or ''}")


def get_walkthrough_processor_health() -> ProcessorHealth:
    processor = _configured_processor()
    local_processor = _configured_local_processor()
    ffmpeg_available = bool(shutil.which("ffmpeg"))
    colmap_resolved = bool(_resolve_binary(settings.walkthrough_colmap_binary))
    opensplat_resolved = bool(_resolve_binary(settings.walkthrough_open_splat_binary))
    colmap_available = colmap_resolved and _binary_probe_succeeds(settings.walkthrough_colmap_binary, ["-h"])
    opensplat_available = opensplat_resolved and _binary_probe_succeeds(settings.walkthrough_open_splat_binary, ["--help"])
    storage_writable = _storage_writable()
    cuda_available = _cuda_available()
    cuda_required = bool(settings.walkthrough_cuda_required)

    if not settings.walkthrough_processing_enabled:
        return ProcessorHealth(
            status="processor_disabled",
            processing_enabled=False,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=ffmpeg_available,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=storage_writable,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message="Walkthrough processing is disabled. Manual splat upload remains available.",
        )
    if not storage_writable:
        return ProcessorHealth(
            status="unknown_error",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=ffmpeg_available,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=False,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message="Walkthrough processor storage is not writable.",
        )
    if not ffmpeg_available:
        return ProcessorHealth(
            status="ffmpeg_missing",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=False,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message="ffmpeg is required to extract walkthrough frames but was not found.",
        )
    if processor in {"", "none"}:
        return ProcessorHealth(
            status="processor_disabled",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message="No local or external Gaussian Splat processor is configured.",
        )
    if processor == "external":
        external_url = (settings.walkthrough_external_processor_url or "").strip()
        return ProcessorHealth(
            status="ready" if external_url else "processor_disabled",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message="External processor URL is configured." if external_url else "External processor URL is not configured.",
        )
    if processor != "local":
        return ProcessorHealth(
            status="unsupported_platform",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message=f"Unsupported walkthrough processor mode: {processor}.",
        )
    if local_processor not in SUPPORTED_LOCAL_PROCESSORS:
        return ProcessorHealth(
            status="unsupported_platform",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message=f"Unsupported local walkthrough processor: {local_processor}.",
        )
    if cuda_required and not cuda_available:
        return ProcessorHealth(
            status="unsupported_platform",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=False,
            cuda_required=True,
            message="CUDA is required for this walkthrough processor but no CUDA runtime was detected.",
        )
    if local_processor == "graphdeco_reference_dev":
        return ProcessorHealth(
            status="unsupported_platform",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message="The Graphdeco reference implementation is not enabled for production use without explicit license approval.",
        )
    if local_processor == "nerfstudio":
        return ProcessorHealth(
            status="unsupported_platform",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message="Nerfstudio Splatfacto is not wired as a local processor in this build.",
        )
    if local_processor == "custom_command":
        parts = shlex.split(settings.walkthrough_local_processor_command or "")
        command_available = bool(parts and _resolve_binary(parts[0]))
        return ProcessorHealth(
            status="ready" if command_available else "processor_disabled",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=colmap_available,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message="Custom local processor command is available." if command_available else "Custom local processor command is not configured or not available.",
        )
    if not colmap_available:
        message = (
            "COLMAP binary was found but could not be executed. Check shared-library/runtime setup."
            if colmap_resolved
            else "COLMAP is required for local walkthrough reconstruction but was not found."
        )
        return ProcessorHealth(
            status="colmap_missing",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=False,
            opensplat_available=opensplat_available,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message=message,
        )
    if local_processor == "opensplat" and not opensplat_available:
        message = (
            "OpenSplat binary was found but could not be executed. Check shared-library/runtime setup."
            if opensplat_resolved
            else "OpenSplat is selected as the local processor but the binary was not found."
        )
        return ProcessorHealth(
            status="opensplat_missing",
            processing_enabled=True,
            processor=processor,
            local_processor=local_processor,
            ffmpeg_available=True,
            colmap_available=True,
            opensplat_available=False,
            storage_writable=True,
            cuda_available=cuda_available,
            cuda_required=cuda_required,
            message=message,
        )
    return ProcessorHealth(
        status="ready",
        processing_enabled=True,
        processor=processor,
        local_processor=local_processor,
        ffmpeg_available=True,
        colmap_available=True,
        opensplat_available=opensplat_available,
        storage_writable=True,
        cuda_available=cuda_available,
        cuda_required=cuda_required,
        message="Walkthrough local processor toolchain is ready.",
    )


def _write_process_log(log_path: Path, *, label: str, command: list[str], completed: subprocess.CompletedProcess[str]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(
        "\n".join(
            [
                f"label={label}",
                f"returncode={completed.returncode}",
                f"command={' '.join(shlex.quote(part) for part in command)}",
                "",
                "[stdout]",
                completed.stdout or "",
                "",
                "[stderr]",
                completed.stderr or "",
            ]
        ),
        encoding="utf-8",
    )


def _run_logged_command(
    command: list[str],
    *,
    label: str,
    log_path: Path,
    timeout_seconds: int,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout_seconds,
        cwd=cwd.as_posix() if cwd else None,
    )
    _write_process_log(log_path, label=label, command=command, completed=completed)
    return completed


def _copy_frames_for_colmap(input_frames_dir: Path, images_dir: Path) -> int:
    images_dir.mkdir(parents=True, exist_ok=True)
    for old_file in images_dir.glob("*"):
        if old_file.is_file():
            old_file.unlink()
    frame_paths = sorted(path for path in input_frames_dir.glob("*.jpg") if path.is_file())
    max_frames = max(int(settings.walkthrough_local_processor_max_frames or settings.walkthrough_max_frames or 300), 1)
    copied = 0
    for index, frame_path in enumerate(frame_paths[:max_frames], start=1):
        destination = images_dir / f"frame_{index:06d}.jpg"
        try:
            destination.hardlink_to(frame_path)
        except OSError:
            shutil.copyfile(frame_path, destination)
        copied += 1
    return copied


def _find_sparse_model(sparse_dir: Path) -> Path | None:
    if not sparse_dir.exists():
        return None
    candidates = sorted(path for path in sparse_dir.iterdir() if path.is_dir())
    for candidate in candidates:
        has_binary_model = all((candidate / filename).exists() for filename in ("cameras.bin", "images.bin", "points3D.bin"))
        has_text_model = all((candidate / filename).exists() for filename in ("cameras.txt", "images.txt", "points3D.txt"))
        if has_binary_model or has_text_model:
            return candidate
    return None


def run_colmap_reconstruction(input_frames_dir: Path, colmap_project_dir: Path, logs_dir: Path) -> ColmapResult:
    colmap_binary = _resolve_binary(settings.walkthrough_colmap_binary)
    if not colmap_binary:
        return ColmapResult(
            status="colmap_missing",
            error_code="colmap_missing",
            error_message="COLMAP is required for local walkthrough reconstruction but was not found.",
        )
    images_dir = colmap_project_dir / "images"
    frame_count = _copy_frames_for_colmap(input_frames_dir, images_dir)
    if frame_count < 2:
        return ColmapResult(
            status="failed",
            error_code="insufficient_frames",
            error_message="At least two extracted frames are required for COLMAP reconstruction.",
        )

    database_path = colmap_project_dir / "database.db"
    sparse_dir = colmap_project_dir / "sparse"
    sparse_dir.mkdir(parents=True, exist_ok=True)
    use_gpu = "1" if _cuda_available() and _colmap_supports_cuda(colmap_binary) else "0"
    timeout_seconds = max(int(settings.walkthrough_local_processor_timeout_seconds or 7200), 60)
    feature_command = [
        colmap_binary,
        "feature_extractor",
        "--database_path",
        database_path.as_posix(),
        "--image_path",
        images_dir.as_posix(),
        "--ImageReader.single_camera",
        "1",
    ]
    feature_gpu_option = _colmap_gpu_option(colmap_binary, "feature_extractor", "FeatureExtraction.use_gpu", "SiftExtraction.use_gpu")
    if feature_gpu_option:
        feature_command.extend([f"--{feature_gpu_option}", use_gpu])
    matcher_command = [
        colmap_binary,
        "exhaustive_matcher",
        "--database_path",
        database_path.as_posix(),
    ]
    matcher_gpu_option = _colmap_gpu_option(colmap_binary, "exhaustive_matcher", "FeatureMatching.use_gpu", "SiftMatching.use_gpu")
    if matcher_gpu_option:
        matcher_command.extend([f"--{matcher_gpu_option}", use_gpu])
    commands = [
        (
            "colmap_feature_extractor",
            feature_command,
        ),
        (
            "colmap_exhaustive_matcher",
            matcher_command,
        ),
        (
            "colmap_mapper",
            [
                colmap_binary,
                "mapper",
                "--database_path",
                database_path.as_posix(),
                "--image_path",
                images_dir.as_posix(),
                "--output_path",
                sparse_dir.as_posix(),
            ],
        ),
    ]
    try:
        for label, command in commands:
            completed = _run_logged_command(
                command,
                label=label,
                log_path=logs_dir / f"{label}.log",
                timeout_seconds=timeout_seconds,
            )
            if completed.returncode != 0:
                return ColmapResult(
                    status="failed",
                    error_code=f"{label}_failed",
                    error_message=f"COLMAP {label.replace('colmap_', '').replace('_', ' ')} failed. Check processor logs on the server.",
                )
    except subprocess.TimeoutExpired:
        return ColmapResult(
            status="failed",
            error_code="colmap_timeout",
            error_message="COLMAP reconstruction timed out.",
        )

    sparse_model = _find_sparse_model(sparse_dir)
    if sparse_model is None:
        return ColmapResult(
            status="failed",
            error_code="colmap_no_sparse_model",
            error_message="COLMAP completed but did not produce a sparse reconstruction.",
        )
    metadata = _analyze_colmap_model(colmap_binary, sparse_model, logs_dir, timeout_seconds)
    return ColmapResult(status="colmap_complete", project_dir=colmap_project_dir, sparse_model_dir=sparse_model, metadata=metadata)


class GaussianSplatProcessor:
    processor_type = "not_configured"
    requires_colmap = False

    def is_available(self) -> bool:
        return False

    def process_frames(self, input_frames_dir: Path, output_dir: Path, *, logs_dir: Path | None = None) -> ProcessingResult:
        return ProcessingResult(
            status="processor_not_configured",
            error_code="processor_not_configured",
            error_message="Gaussian Splat processing is not configured for this environment.",
        )

    def process_colmap_project(self, colmap_project_dir: Path, output_dir: Path, *, logs_dir: Path | None = None) -> ProcessingResult:
        return self.process_frames(colmap_project_dir, output_dir, logs_dir=logs_dir)


class NotConfiguredGaussianSplatProcessor(GaussianSplatProcessor):
    processor_type = "not_configured"


class ExternalGaussianSplatProcessor(GaussianSplatProcessor):
    processor_type = "external_processor"

    def is_available(self) -> bool:
        return bool((settings.walkthrough_external_processor_url or "").strip())

    def process_frames(self, input_frames_dir: Path, output_dir: Path, *, logs_dir: Path | None = None) -> ProcessingResult:
        if not self.is_available():
            return ProcessingResult(
                status="processor_not_configured",
                error_code="external_processor_missing",
                error_message="External Gaussian Splat processor URL is not configured.",
            )
        return ProcessingResult(
            status="processor_not_configured",
            error_code="external_processor_not_implemented",
            error_message="External processor adapter is configured but no dispatch client has been implemented yet.",
        )


class OpenSplatLocalProcessor(GaussianSplatProcessor):
    processor_type = "opensplat"
    requires_colmap = True

    def is_available(self) -> bool:
        return bool(_resolve_binary(settings.walkthrough_open_splat_binary))

    def process_colmap_project(self, colmap_project_dir: Path, output_dir: Path, *, logs_dir: Path | None = None) -> ProcessingResult:
        binary = _resolve_binary(settings.walkthrough_open_splat_binary)
        if not binary:
            return ProcessingResult(
                status="opensplat_missing",
                error_code="opensplat_missing",
                error_message="OpenSplat is selected as the local processor but the binary was not found.",
            )
        output_dir.mkdir(parents=True, exist_ok=True)
        output_format = (settings.walkthrough_local_processor_output_format or "ply").strip().lower()
        if output_format not in {"ply", "splat"}:
            output_format = "ply"
        output_path = output_dir / f"splat.{output_format}"
        command = [binary, colmap_project_dir.as_posix()]
        if output_format == "splat":
            command.extend(["-o", output_path.as_posix()])
        timeout_seconds = max(int(settings.walkthrough_local_processor_timeout_seconds or 7200), 60)
        try:
            completed = _run_logged_command(
                command,
                label="opensplat",
                log_path=(logs_dir or output_dir) / "opensplat.log",
                timeout_seconds=timeout_seconds,
                cwd=output_dir if output_format == "ply" else None,
            )
        except subprocess.TimeoutExpired:
            return ProcessingResult(
                status="failed",
                error_code="opensplat_timeout",
                error_message="OpenSplat processing timed out.",
            )
        if completed.returncode != 0:
            return ProcessingResult(
                status="failed",
                error_code="opensplat_failed",
                error_message="OpenSplat failed while generating the walkthrough splat. Check processor logs on the server.",
            )
        if not output_path.exists() or output_path.stat().st_size == 0:
            candidates = sorted(
                path for path in output_dir.iterdir()
                if path.is_file() and path.suffix.lower() in SUPPORTED_SPLAT_EXTENSIONS and path.stat().st_size > 0
            )
            if not candidates:
                return ProcessingResult(
                    status="failed",
                    error_code="opensplat_no_asset",
                    error_message="OpenSplat completed but did not produce a supported .ply or .splat asset.",
                )
            output_path = candidates[0]
        return ProcessingResult(
            status="splat_generated",
            asset_path=output_path,
            metadata={
                "processor": "opensplat",
                "viewer_asset_format": output_path.suffix.lower().lstrip("."),
                "splat_output_size_bytes": output_path.stat().st_size,
            },
        )


class LocalCommandGaussianSplatProcessor(GaussianSplatProcessor):
    processor_type = "local_command"

    def _command_parts(self) -> list[str]:
        configured = (settings.walkthrough_local_processor_command or "").strip()
        return shlex.split(configured) if configured else []

    def is_available(self) -> bool:
        parts = self._command_parts()
        return bool(parts and _resolve_binary(parts[0]))

    def process_frames(self, input_frames_dir: Path, output_dir: Path, *, logs_dir: Path | None = None) -> ProcessingResult:
        parts = self._command_parts()
        if not parts:
            return ProcessingResult(
                status="processor_not_configured",
                error_code="local_processor_missing",
                error_message="Local Gaussian Splat processor command is not configured.",
            )
        binary = _resolve_binary(parts[0])
        if not binary:
            return ProcessingResult(
                status="processor_not_configured",
                error_code="local_processor_unavailable",
                error_message=f"Local Gaussian Splat processor executable was not found: {parts[0]}.",
            )

        output_dir.mkdir(parents=True, exist_ok=True)
        command = [binary, *parts[1:], input_frames_dir.as_posix(), output_dir.as_posix()]
        timeout_seconds = max(int(settings.walkthrough_local_processor_timeout_seconds or 7200), 60)
        try:
            completed = _run_logged_command(
                command,
                label="local_command_processor",
                log_path=(logs_dir or output_dir) / "local-command.log",
                timeout_seconds=timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            return ProcessingResult(status="failed", error_code="local_processor_timeout", error_message="Local Gaussian Splat processor timed out.")
        if completed.returncode != 0:
            return ProcessingResult(
                status="failed",
                error_code="local_processor_failed",
                error_message="Local Gaussian Splat processor failed. Check processor logs on the server.",
            )

        candidates = sorted(
            path for path in output_dir.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_SPLAT_EXTENSIONS and path.stat().st_size > 0
        )
        if not candidates:
            return ProcessingResult(
                status="failed",
                error_code="local_processor_no_asset",
                error_message="Local processor completed but did not produce a supported .splat, .ksplat, or .ply asset.",
            )
        return ProcessingResult(status="splat_generated", asset_path=candidates[0])


class UnsupportedLocalProcessor(GaussianSplatProcessor):
    def __init__(self, processor_type: str, message: str):
        self.processor_type = processor_type
        self._message = message

    def process_frames(self, input_frames_dir: Path, output_dir: Path, *, logs_dir: Path | None = None) -> ProcessingResult:
        return ProcessingResult(
            status="processor_not_configured",
            error_code=f"{self.processor_type}_not_configured",
            error_message=self._message,
        )


def get_gaussian_splat_processor() -> GaussianSplatProcessor:
    mode = _configured_processor()
    if mode == "local":
        local_processor = _configured_local_processor()
        if local_processor == "opensplat":
            return OpenSplatLocalProcessor()
        if local_processor == "custom_command" or settings.walkthrough_local_processor_command:
            return LocalCommandGaussianSplatProcessor()
        if local_processor == "graphdeco_reference_dev":
            return UnsupportedLocalProcessor(
                "graphdeco_reference_dev",
                "The Graphdeco reference implementation is not enabled for production use without explicit license approval.",
            )
        if local_processor == "nerfstudio":
            return UnsupportedLocalProcessor(
                "nerfstudio",
                "Nerfstudio Splatfacto is not wired as a local processor in this build.",
            )
        return UnsupportedLocalProcessor(local_processor, f"Unsupported local walkthrough processor: {local_processor}.")
    if mode == "external":
        return ExternalGaussianSplatProcessor()
    return NotConfiguredGaussianSplatProcessor()
