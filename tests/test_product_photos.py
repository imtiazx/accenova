"""Product photos: every product marked image_available has its padded photo, and only those files are served."""
from pathlib import Path

from fastapi.testclient import TestClient

from backend.catalog.repository import load_catalog
from backend.main import app

ROOT = Path(__file__).resolve().parents[1]


def test_every_product_marked_with_a_photo_has_a_square_jpeg():
    marked = [p for p in load_catalog() if p["image_available"]]
    assert len(marked) == 250   # every product now has its photo
    for p in marked:
        path = ROOT / p["image_path"]
        data = path.read_bytes()
        assert p["image_path"] == f"images/{p['product_id']}.jpg" and data[:3] == b"\xff\xd8\xff"
        # The photos were padded to a square, so width and height in the JPEG frame header match.
        i = 2
        while i < len(data):
            marker, size = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
            if marker in (0xC0, 0xC2):
                height, width = int.from_bytes(data[i + 5:i + 7], "big"), int.from_bytes(data[i + 7:i + 9], "big")
                assert width == height, p["product_id"]
                break
            i += 2 + size


def test_photo_route_serves_only_catalog_photo_names():
    client = TestClient(app)
    ok = client.get("/images/GHI-01-001.jpg")
    assert ok.status_code == 200 and ok.headers["content-type"] == "image/jpeg"
    assert "max-age" in ok.headers["cache-control"]
    for name in ["GHI-09-999.jpg", "originals", "..%2F.env", "GHI-01-001.png", "x.jpg"]:
        assert client.get(f"/images/{name}").status_code == 404, name
    assert client.get("/images/originals/Screenshot.png").status_code == 404
