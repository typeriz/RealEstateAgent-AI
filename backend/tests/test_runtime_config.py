from app.core.config import Settings


def test_frontend_base_url_origin_is_allowed_for_cors():
    settings = Settings(
        frontend_base_url="http://172.24.240.1:3000",
        cors_origins=["http://localhost:3000"],
    )

    assert "http://172.24.240.1:3000" in settings.cors_origins
