from __future__ import annotations

import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings


SUPPORTED_SPLAT_EXTENSIONS = {".splat", ".ksplat", ".ply"}


@dataclass(frozen=True)
class ProcessingResult:
    status: str
    asset_path: Path | None = None
    error_code: str | None = None
    error_message: str | None = None


class GaussianSplatProcessor:
    processor_type = "not_configured"

    def is_available(self) -> bool:
        return False

    def process_frames(self, input_frames_dir: Path, output_dir: Path) -> ProcessingResult:
        return ProcessingResult(
            status="processor_not_configured",
            error_code="processor_not_configured",
            error_message="Gaussian Splat processing is not configured for this environment.",
        )


class NotConfiguredGaussianSplatProcessor(GaussianSplatProcessor):
    processor_type = "not_configured"


class ExternalGaussianSplatProcessor(GaussianSplatProcessor):
    processor_type = "external_processor"

    def is_available(self) -> bool:
        return bool((settings.walkthrough_external_processor_url or "").strip())

    def process_frames(self, input_frames_dir: Path, output_dir: Path) -> ProcessingResult:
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


class LocalCommandGaussianSplatProcessor(GaussianSplatProcessor):
    processor_type = "local_processor"

    def _command_parts(self) -> list[str]:
        configured = (settings.walkthrough_local_processor_command or "").strip()
        return shlex.split(configured) if configured else []

    def is_available(self) -> bool:
        parts = self._command_parts()
        return bool(parts and shutil.which(parts[0]))

    def process_frames(self, input_frames_dir: Path, output_dir: Path) -> ProcessingResult:
        parts = self._command_parts()
        if not parts:
            return ProcessingResult(
                status="processor_not_configured",
                error_code="local_processor_missing",
                error_message="Local Gaussian Splat processor command is not configured.",
            )
        if not shutil.which(parts[0]):
            return ProcessingResult(
                status="processor_not_configured",
                error_code="local_processor_unavailable",
                error_message=f"Local Gaussian Splat processor executable was not found: {parts[0]}.",
            )

        output_dir.mkdir(parents=True, exist_ok=True)
        completed = subprocess.run(
            [*parts, input_frames_dir.as_posix(), output_dir.as_posix()],
            check=False,
            capture_output=True,
            text=True,
            timeout=60 * 60,
        )
        if completed.returncode != 0:
            return ProcessingResult(
                status="failed",
                error_code="local_processor_failed",
                error_message=(completed.stderr or completed.stdout or "Local Gaussian Splat processor failed.").strip()[:2000],
            )

        candidates = sorted(
            path for path in output_dir.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED_SPLAT_EXTENSIONS
        )
        if not candidates:
            return ProcessingResult(
                status="failed",
                error_code="local_processor_no_asset",
                error_message="Local processor completed but did not produce a supported .splat, .ksplat, or .ply asset.",
            )
        return ProcessingResult(status="splat_generated", asset_path=candidates[0])


def get_gaussian_splat_processor() -> GaussianSplatProcessor:
    mode = (settings.walkthrough_processor or "none").strip().lower()
    if mode == "local":
        return LocalCommandGaussianSplatProcessor()
    if mode == "external":
        return ExternalGaussianSplatProcessor()
    return NotConfiguredGaussianSplatProcessor()
