from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.db import create_listing
from app.db.models import User
from app.main import app
from app.models.managed_download import ManagedDownload
from app.models.property_walkthrough import WalkthroughProcessingJob
from app.services.assistant import _deterministic_plan
from app.services.gaussian_splat_processors import run_colmap_reconstruction
from app.services.walkthroughs import create_walkthrough_processing_job, get_walkthrough, run_walkthrough_processing_job, serialize_walkthrough
from app.services.assistant_tools import execute_tool


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str = "riz@northstarrealty.ai", password: str = "Password123!") -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


def _register_admin(prefix: str) -> dict:
    suffix = uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        json={
            "username": f"{prefix}_{suffix}",
            "full_name": f"{prefix.title()} Admin",
            "email": f"{prefix}.{suffix}@example.com",
            "password": "Password123!",
            "team_name": f"{prefix.title()} Realty",
            "role": "admin",
        },
    )
    assert response.status_code == 200
    return response.json()


def _create_listing_for_email(email: str, *, address: str = "4417 Laurel Canyon Blvd") -> int:
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).first()
        assert user is not None
        listing = create_listing(
            db,
            {
                "team_id": user.team_id,
                "address": address,
                "price": 1295000,
                "property_type": "Single-family home",
                "bedrooms": 4,
                "bathrooms": 3,
                "square_feet": 2410,
                "city": "Studio City",
                "neighborhood": "Laurel Canyon",
                "status": "available",
                "image_url": "",
                "monthly_views": 0,
                "lead_count": 0,
                "estimated_revenue": 0,
                "hoa_information": "No HOA",
                "tone": "polished, premium, warm",
                "features": ["open kitchen", "view deck"],
                "upgrades": ["new floors"],
                "neighborhood_highlights": ["canyon views"],
                "gallery_images": [],
            },
        )
        return int(listing.id)


def _create_walkthrough(headers: dict[str, str], *, listing_id: int | None = None) -> dict:
    payload: dict[str, object] = {
        "title": "Laurel Canyon 3D walkthrough",
        "property_address": "4417 Laurel Canyon Blvd",
    }
    if listing_id is not None:
        payload["listing_id"] = listing_id
    response = client.post("/api/walkthroughs", headers=headers, json=payload)
    assert response.status_code == 200
    return response.json()


def test_walkthrough_create_upload_process_disabled_and_assets_are_managed(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    listing_id = _create_listing_for_email(auth["user"]["email"])
    monkeypatch.setattr("app.core.config.settings.walkthrough_processing_enabled", False)

    walkthrough = _create_walkthrough(headers, listing_id=listing_id)
    assert walkthrough["status"] == "draft"
    assert walkthrough["listing_id"] == listing_id

    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/video",
        headers=headers,
        files={"video": ("walkthrough.mp4", b"not-a-real-video-but-valid-upload-contract", "video/mp4")},
    )
    assert upload.status_code == 200
    uploaded = upload.json()
    assert uploaded["status"] == "uploaded"
    assert uploaded["source_video_file_id"]
    assert "source_video_path" not in uploaded

    process = client.post(f"/api/walkthroughs/{walkthrough['id']}/process", headers=headers)
    assert process.status_code == 200
    processed = process.json()
    assert processed["status"] == "processor_not_configured"
    assert processed["processing_job"]["status"] == "processor_not_configured"
    assert processed["processing_job"]["error_code"] == "processing_disabled"

    assets = client.get(f"/api/walkthroughs/{walkthrough['id']}/assets", headers=headers)
    assert assets.status_code == 200
    asset_payload = assets.json()
    assert len(asset_payload["items"]) == 1
    assert asset_payload["items"][0]["asset_type"] == "video"
    assert asset_payload["items"][0]["file_url"].startswith("/api/downloads/")

    with SessionLocal() as db:
        download = db.query(ManagedDownload).filter(ManagedDownload.id == uploaded["source_video_file_id"]).first()
        assert download is not None
        assert download.category == "walkthrough_video"
        assert download.source_label == "walkthrough_source_video"
        assert download.related_entity_type == "walkthrough"
        assert download.storage_path


def test_manual_splat_upload_marks_walkthrough_ready_and_viewer_uses_controlled_urls():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    walkthrough = _create_walkthrough(headers)

    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/splat-asset",
        headers=headers,
        files={"asset": ("tour.ksplat", b"ksplat-bytes", "application/octet-stream")},
    )

    assert upload.status_code == 200
    ready = upload.json()
    assert ready["status"] == "ready"
    splat_assets = [asset for asset in ready["assets"] if asset["asset_type"] == "gaussian_splat"]
    assert len(splat_assets) == 1
    assert splat_assets[0]["file_url"].startswith("/api/downloads/")
    assert "storage_path" not in splat_assets[0]

    viewer = client.get(f"/api/walkthroughs/{walkthrough['id']}/viewer", headers=headers)
    assert viewer.status_code == 200
    payload = viewer.json()
    assert payload["status"] == "ready"
    assert payload["viewer_asset"]["asset_format"] == "ksplat"
    assert payload["viewer_asset"]["url"].startswith("/api/downloads/")
    assert "storage_path" not in str(payload)


def test_processing_reports_ffmpeg_missing_when_enabled_without_ffmpeg(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    monkeypatch.setattr("app.core.config.settings.walkthrough_processing_enabled", True)
    monkeypatch.setattr("app.services.walkthroughs.shutil.which", lambda executable: None if executable == "ffmpeg" else executable)
    walkthrough = _create_walkthrough(headers)
    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/video",
        headers=headers,
        files={"video": ("walkthrough.mp4", b"video-placeholder", "video/mp4")},
    )
    assert upload.status_code == 200

    process = client.post(f"/api/walkthroughs/{walkthrough['id']}/process", headers=headers)

    assert process.status_code == 200
    status = client.get(f"/api/walkthroughs/{walkthrough['id']}", headers=headers)
    assert status.status_code == 200
    payload = status.json()
    assert payload["status"] == "ffmpeg_missing"
    assert payload["processing_job"]["status"] == "ffmpeg_missing"
    assert payload["processing_job"]["error_code"] == "ffmpeg_missing"


def test_repeated_process_click_reuses_existing_non_actionable_job(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    monkeypatch.setattr("app.core.config.settings.walkthrough_processing_enabled", False)
    walkthrough = _create_walkthrough(headers)
    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/video",
        headers=headers,
        files={"video": ("walkthrough.mp4", b"video-placeholder", "video/mp4")},
    )
    assert upload.status_code == 200

    first = client.post(f"/api/walkthroughs/{walkthrough['id']}/process", headers=headers)
    second = client.post(f"/api/walkthroughs/{walkthrough['id']}/process", headers=headers)

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["processing_job"]["id"] == first.json()["processing_job"]["id"]
    with SessionLocal() as db:
        job_count = db.query(WalkthroughProcessingJob).filter(WalkthroughProcessingJob.walkthrough_id == walkthrough["id"]).count()
        assert job_count == 1


def test_processing_enabled_extracts_frames_and_serializes_fresh_job_state(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    monkeypatch.setattr("app.core.config.settings.walkthrough_processing_enabled", True)
    monkeypatch.setattr("app.services.walkthroughs.shutil.which", lambda executable: "/usr/bin/ffmpeg" if executable == "ffmpeg" else executable)

    def fake_run(command, **_kwargs):
        if command[0].endswith("nvidia-smi"):
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        if command[0].endswith("ffprobe"):
            return SimpleNamespace(returncode=0, stdout="12.5", stderr="")
        if "-h" in command or "--help" in command:
            return SimpleNamespace(returncode=0, stdout="usage", stderr="")
        output = Path(command[-1])
        if "%05d" in output.name:
            (output.parent / "frame_00001.jpg").write_bytes(b"jpeg-frame")
        elif "%06d" in output.name:
            (output.parent / "frame_000001.jpg").write_bytes(b"jpeg-frame")
        else:
            output.write_bytes(b"jpeg-thumbnail")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("app.services.walkthroughs.subprocess.run", fake_run)
    monkeypatch.setattr("app.services.gaussian_splat_processors.subprocess.run", fake_run)
    walkthrough = _create_walkthrough(headers)
    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/video",
        headers=headers,
        files={"video": ("walkthrough.mp4", b"video-placeholder", "video/mp4")},
    )
    assert upload.status_code == 200

    with SessionLocal() as db:
        user = db.query(User).filter(User.email == auth["user"]["email"]).first()
        assert user is not None
        row = get_walkthrough(db, walkthrough["id"], team_id=user.team_id, user_id=user.id)
        assert row is not None
        job = create_walkthrough_processing_job(db, walkthrough=row)
        run_walkthrough_processing_job(job.id)
        db.refresh(row)
        payload = serialize_walkthrough(db, row)

    assert payload["status"] == "processor_not_configured"
    assert payload["processing_job"]["status"] == "processor_not_configured"
    assert payload["processing_job"]["error_code"] == "processor_not_configured"
    assert payload["processing_job"]["frame_count"] == 1
    assert any(asset["asset_type"] == "frame_set" for asset in payload["assets"])
    assert any(asset["asset_type"] == "thumbnail" for asset in payload["assets"])


def test_processor_health_reports_missing_local_toolchain(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    monkeypatch.setattr("app.core.config.settings.walkthrough_processing_enabled", True)
    monkeypatch.setattr("app.core.config.settings.walkthrough_processor", "local")
    monkeypatch.setattr("app.core.config.settings.walkthrough_local_processor", "opensplat")
    monkeypatch.setattr("app.services.gaussian_splat_processors.shutil.which", lambda executable: None)

    response = client.get("/api/walkthroughs/processor-health", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ffmpeg_missing"
    assert payload["processor"] == "local"
    assert payload["local_processor"] == "opensplat"
    assert payload["ffmpeg_available"] is False
    assert payload["colmap_available"] is False
    assert payload["opensplat_available"] is False
    assert "storage_path" not in str(payload)


def test_local_processing_reports_colmap_missing_after_frame_extraction(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    monkeypatch.setattr("app.core.config.settings.walkthrough_processing_enabled", True)
    monkeypatch.setattr("app.core.config.settings.walkthrough_processor", "local")
    monkeypatch.setattr("app.core.config.settings.walkthrough_local_processor", "opensplat")
    monkeypatch.setattr("app.services.walkthroughs.shutil.which", lambda executable: "/usr/bin/ffmpeg" if executable == "ffmpeg" else executable)
    monkeypatch.setattr(
        "app.services.gaussian_splat_processors.shutil.which",
        lambda executable: None if executable == "colmap" else f"/usr/bin/{executable}",
    )

    def fake_run(command, **_kwargs):
        if command[0].endswith("nvidia-smi"):
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        if "-h" in command or "--help" in command:
            return SimpleNamespace(returncode=0, stdout="usage", stderr="")
        output = Path(command[-1])
        if "%06d" in output.name or "%05d" in output.name:
            (output.parent / "frame_000001.jpg").write_bytes(b"jpeg-frame")
        else:
            output.write_bytes(b"jpeg-thumbnail")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("app.services.walkthroughs.subprocess.run", fake_run)
    monkeypatch.setattr("app.services.gaussian_splat_processors.subprocess.run", fake_run)
    walkthrough = _create_walkthrough(headers)
    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/video",
        headers=headers,
        files={"video": ("walkthrough.mp4", b"video-placeholder", "video/mp4")},
    )
    assert upload.status_code == 200

    with SessionLocal() as db:
        user = db.query(User).filter(User.email == auth["user"]["email"]).first()
        assert user is not None
        row = get_walkthrough(db, walkthrough["id"], team_id=user.team_id, user_id=user.id)
        assert row is not None
        job = create_walkthrough_processing_job(db, walkthrough=row)
        run_walkthrough_processing_job(job.id)
        db.refresh(row)
        payload = serialize_walkthrough(db, row)

    assert payload["status"] == "colmap_missing"
    assert payload["processing_job"]["status"] == "colmap_missing"
    assert payload["processing_job"]["error_code"] == "colmap_missing"
    assert payload["processing_job"]["frame_count"] == 1
    assert any(asset["asset_type"] == "frame_set" for asset in payload["assets"])
    assert "storage_path" not in str(payload)


def test_processor_health_rejects_broken_colmap_binary(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    monkeypatch.setattr("app.core.config.settings.walkthrough_processing_enabled", True)
    monkeypatch.setattr("app.core.config.settings.walkthrough_processor", "local")
    monkeypatch.setattr("app.core.config.settings.walkthrough_local_processor", "opensplat")
    monkeypatch.setattr("app.services.gaussian_splat_processors.shutil.which", lambda executable: f"/usr/bin/{executable}")

    def fake_run(command, **_kwargs):
        if command[0].endswith("colmap") and "-h" in command:
            return SimpleNamespace(returncode=127, stdout="", stderr="error while loading shared libraries: libfaiss.so")
        return SimpleNamespace(returncode=0, stdout="usage", stderr="")

    monkeypatch.setattr("app.services.gaussian_splat_processors.subprocess.run", fake_run)

    response = client.get("/api/walkthroughs/processor-health", headers=headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "colmap_missing"
    assert payload["colmap_available"] is False
    assert payload["opensplat_available"] is True
    assert "shared-library" in payload["message"]
    assert "storage_path" not in str(payload)


def test_colmap_cpu_binary_disables_gpu_flags(monkeypatch, tmp_path):
    monkeypatch.setattr("app.core.config.settings.walkthrough_colmap_binary", "colmap")
    monkeypatch.setattr("app.services.gaussian_splat_processors.shutil.which", lambda executable: f"/usr/bin/{executable}")
    commands: list[list[str]] = []

    def fake_run(command, **_kwargs):
        commands.append(list(command))
        if command[0].endswith("nvidia-smi"):
            return SimpleNamespace(returncode=0, stdout="GPU 0", stderr="")
        if command[0].endswith("colmap") and "feature_extractor" in command and "-h" in command:
            return SimpleNamespace(returncode=0, stdout="--FeatureExtraction.use_gpu arg (=1)", stderr="")
        if command[0].endswith("colmap") and "exhaustive_matcher" in command and "-h" in command:
            return SimpleNamespace(returncode=0, stdout="--FeatureMatching.use_gpu arg (=1)", stderr="")
        if command[0].endswith("colmap") and "-h" in command:
            return SimpleNamespace(returncode=0, stdout="COLMAP 4.0.4 without CUDA", stderr="")
        if "mapper" in command:
            sparse_model = Path(command[command.index("--output_path") + 1]) / "0"
            sparse_model.mkdir(parents=True, exist_ok=True)
            (sparse_model / "cameras.bin").write_bytes(b"cameras")
            (sparse_model / "images.bin").write_bytes(b"images")
            (sparse_model / "points3D.bin").write_bytes(b"points")
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr("app.services.gaussian_splat_processors.subprocess.run", fake_run)
    frames = tmp_path / "frames"
    frames.mkdir()
    (frames / "frame_000001.jpg").write_bytes(b"jpeg-1")
    (frames / "frame_000002.jpg").write_bytes(b"jpeg-2")

    result = run_colmap_reconstruction(frames, tmp_path / "colmap", tmp_path / "logs")

    assert result.status == "colmap_complete"
    feature_command = next(command for command in commands if "feature_extractor" in command and "--database_path" in command)
    matcher_command = next(command for command in commands if "exhaustive_matcher" in command and "--database_path" in command)
    assert feature_command[feature_command.index("--FeatureExtraction.use_gpu") + 1] == "0"
    assert matcher_command[matcher_command.index("--FeatureMatching.use_gpu") + 1] == "0"


def test_local_opensplat_pipeline_registers_generated_ply(monkeypatch):
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    monkeypatch.setattr("app.core.config.settings.walkthrough_processing_enabled", True)
    monkeypatch.setattr("app.core.config.settings.walkthrough_processor", "local")
    monkeypatch.setattr("app.core.config.settings.walkthrough_local_processor", "opensplat")
    monkeypatch.setattr("app.core.config.settings.walkthrough_local_processor_output_format", "ply")
    monkeypatch.setattr("app.core.config.settings.walkthrough_local_processor_timeout_seconds", 30)
    monkeypatch.setattr("app.services.walkthroughs.shutil.which", lambda executable: "/usr/bin/ffmpeg" if executable == "ffmpeg" else executable)
    monkeypatch.setattr("app.services.gaussian_splat_processors.shutil.which", lambda executable: f"/usr/bin/{executable}")

    processor_commands: list[list[str]] = []

    def fake_run(command, **_kwargs):
        processor_commands.append(list(command))
        if command[0].endswith("nvidia-smi"):
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        if command[0].endswith("colmap") and "feature_extractor" in command and "-h" in command:
            return SimpleNamespace(returncode=0, stdout="--FeatureExtraction.use_gpu arg (=1)", stderr="")
        if command[0].endswith("colmap") and "exhaustive_matcher" in command and "-h" in command:
            return SimpleNamespace(returncode=0, stdout="--FeatureMatching.use_gpu arg (=1)", stderr="")
        if command[0].endswith("colmap") and "model_analyzer" in command:
            return SimpleNamespace(
                returncode=0,
                stdout="Registered images: 2\nPoints: 123\nMean track length: 2.000000\n",
                stderr="",
            )
        if "-h" in command or "--help" in command:
            return SimpleNamespace(returncode=0, stdout="usage", stderr="")
        if command[0].endswith("ffmpeg"):
            output = Path(command[-1])
            if "%06d" in output.name or "%05d" in output.name:
                (output.parent / "frame_000001.jpg").write_bytes(b"jpeg-frame")
                (output.parent / "frame_000002.jpg").write_bytes(b"jpeg-frame")
            else:
                output.write_bytes(b"jpeg-thumbnail")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if "mapper" in command:
            sparse_model = Path(command[command.index("--output_path") + 1]) / "0"
            sparse_model.mkdir(parents=True, exist_ok=True)
            (sparse_model / "cameras.bin").write_bytes(b"cameras")
            (sparse_model / "images.bin").write_bytes(b"images")
            (sparse_model / "points3D.bin").write_bytes(b"points")
        elif command[0].endswith("opensplat"):
            output = Path(command[command.index("-o") + 1]) if "-o" in command else Path(_kwargs["cwd"]) / "splat.ply"
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(b"ply\nformat binary_little_endian 1.0\n")
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr("app.services.walkthroughs.subprocess.run", fake_run)
    monkeypatch.setattr("app.services.gaussian_splat_processors.subprocess.run", fake_run)
    walkthrough = _create_walkthrough(headers)
    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/video",
        headers=headers,
        files={"video": ("walkthrough.mp4", b"video-placeholder", "video/mp4")},
    )
    assert upload.status_code == 200

    with SessionLocal() as db:
        user = db.query(User).filter(User.email == auth["user"]["email"]).first()
        assert user is not None
        row = get_walkthrough(db, walkthrough["id"], team_id=user.team_id, user_id=user.id)
        assert row is not None
        job = create_walkthrough_processing_job(db, walkthrough=row)
        run_walkthrough_processing_job(job.id)
        db.refresh(row)
        payload = serialize_walkthrough(db, row)

    assert payload["status"] == "ready"
    assert payload["processing_job"]["status"] == "ready"
    assert payload["processing_job"]["processor_type"] == "opensplat"
    assert payload["processing_job"]["frame_count"] == 2
    assert payload["processing_job"]["quality_estimate"] == "poor"
    assert payload["processing_job"]["metrics"]["extracted_frame_count"] == 2
    assert payload["processing_job"]["metrics"]["colmap_registered_images"] == 2
    assert payload["processing_job"]["metrics"]["colmap_sparse_points"] == 123
    assert payload["processing_job"]["metrics"]["viewer_asset_format"] == "ply"
    assert payload["processing_job"]["metrics"]["splat_output_size_bytes"] > 0
    assert any("few frames" in warning.lower() for warning in payload["processing_job"]["quality_warnings"])
    splat_assets = [asset for asset in payload["assets"] if asset["asset_type"] == "gaussian_splat"]
    assert len(splat_assets) == 1
    assert splat_assets[0]["filename"].endswith(".ply")
    assert splat_assets[0]["asset_format"] == "ply"
    assert payload["processing_job"]["viewer_asset_file_id"] == splat_assets[0]["managed_download_id"]
    assert any("feature_extractor" in command for command in processor_commands)
    assert any("exhaustive_matcher" in command for command in processor_commands)
    assert any("mapper" in command for command in processor_commands)
    assert any(command[0].endswith("opensplat") for command in processor_commands)
    assert "storage_path" not in str(payload)


def test_walkthrough_access_is_team_scoped():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    walkthrough = _create_walkthrough(headers)

    other = _register_admin("walkthrough_other")
    other_headers = _auth_headers(other["access_token"])

    response = client.get(f"/api/walkthroughs/{walkthrough['id']}", headers=other_headers)

    assert response.status_code == 404


def test_walkthrough_share_token_exposes_only_viewer_assets():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    walkthrough = _create_walkthrough(headers)
    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/splat-asset",
        headers=headers,
        files={"asset": ("tour.ply", b"ply\n", "application/octet-stream")},
    )
    assert upload.status_code == 200

    share = client.post(f"/api/walkthroughs/{walkthrough['id']}/share-link", headers=headers, json={"expires_in_hours": 24})
    assert share.status_code == 200
    token = share.json()["token"]
    assert share.json()["public_url"].endswith(f"/walkthroughs/tour/{token}")

    viewer = client.get(f"/api/walkthroughs/shared/{token}/viewer")
    assert viewer.status_code == 200
    payload = viewer.json()
    assert payload["walkthrough"]["id"] == walkthrough["id"]
    assert payload["viewer_asset"]["url"].startswith(f"/api/walkthroughs/shared/{token}/assets/")
    assert payload["quality"]["estimate"] == "unknown"
    assert payload["quality"]["viewer_fallback_available"] is False
    assert "team_id" not in payload["walkthrough"]
    assert "storage_path" not in str(payload)


def test_assistant_walkthrough_tools_return_managed_metadata_only():
    auth = _login()
    headers = _auth_headers(auth["access_token"])
    walkthrough = _create_walkthrough(headers)
    upload = client.post(
        f"/api/walkthroughs/{walkthrough['id']}/splat-asset",
        headers=headers,
        files={"asset": ("tour.splat", b"splat-bytes", "application/octet-stream")},
    )
    assert upload.status_code == 200

    with SessionLocal() as db:
        user = db.query(User).filter(User.email == auth["user"]["email"]).first()
        assert user is not None
        context = {"team_id": user.team_id, "user_id": user.id, "assistant_auto_mode": "auto"}
        list_result = execute_tool(db, "listWalkthroughs", {"limit": 5}, context)
        assert list_result.status == "completed"
        assert any(item["id"] == walkthrough["id"] for item in list_result.result_payload["items"])

        status_result = execute_tool(db, "getWalkthroughStatus", {"walkthrough_id": walkthrough["id"]}, context)
        assert status_result.status == "completed"
        assert status_result.result_payload["walkthrough"]["status"] == "ready"
        assert status_result.result_payload["summary"]["quality_estimate"] == "unknown"
        assert status_result.result_payload["summary"]["viewer_asset_ready"] is True
        assert "Quality estimate" in status_result.description
        assert "storage_path" not in str(status_result.result_payload)

        health_result = execute_tool(db, "getWalkthroughProcessorHealth", {}, context)
        assert health_result.status == "completed"
        assert "processor_health" in health_result.result_payload
        assert "storage_path" not in str(health_result.result_payload)

        health_plan = _deterministic_plan(db, "Is the walkthrough processor configured?", context)
        assert health_plan["actions"][0]["tool_name"] == "getWalkthroughProcessorHealth"

        share_result = execute_tool(db, "createWalkthroughShareLink", {"walkthrough_id": walkthrough["id"]}, context)
        assert share_result.status == "completed"
        assert share_result.result_payload["public_url"].startswith("http://localhost:3000/walkthroughs/tour/")
        assert "storage_path" not in str(share_result.result_payload)
