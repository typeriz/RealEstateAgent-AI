#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if BACKEND.as_posix() not in sys.path:
    sys.path.insert(0, BACKEND.as_posix())


def main() -> int:
    from app.core.config import settings
    from app.services.gaussian_splat_processors import get_walkthrough_processor_health
    from app.services.walkthroughs import walkthrough_storage_root

    health = get_walkthrough_processor_health().to_dict()
    payload = {
        "walkthrough_processing_enabled": bool(settings.walkthrough_processing_enabled),
        "walkthrough_processor": settings.walkthrough_processor,
        "walkthrough_local_processor": settings.walkthrough_local_processor,
        "walkthrough_colmap_binary": settings.walkthrough_colmap_binary,
        "walkthrough_open_splat_binary": settings.walkthrough_open_splat_binary,
        "walkthrough_local_processor_output_format": settings.walkthrough_local_processor_output_format,
        "walkthrough_cuda_required": bool(settings.walkthrough_cuda_required),
        "walkthrough_storage_root": walkthrough_storage_root().as_posix(),
        "health": health,
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if health["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
