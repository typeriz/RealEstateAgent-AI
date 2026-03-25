from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)

TINY_PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wn7xS8AAAAASUVORK5CYII="


def test_generate_listing_draft_from_images():
    response = client.post(
        "/api/listings/drafts/from-images",
        json={
            "address": "910 Harbor View Ave",
            "city": "Long Beach",
            "neighborhood": "Belmont Shore",
            "price": 1350000,
            "property_type": "Townhome",
            "hoa_information": "No HOA",
            "broker_notes": "Open kitchen, rooftop deck, bright living room, garage parking.",
            "images": [
                {
                    "filename": "front.png",
                    "content_type": "image/png",
                    "data_url": TINY_PNG,
                }
            ],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["headline"]
    assert payload["mls_description"]
    assert payload["zillow_description"]
    assert payload["redfin_description"]
    assert payload["image_urls"]
    assert "confidence_summary" in payload["facts"]
