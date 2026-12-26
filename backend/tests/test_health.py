from app import create_app


def test_health_endpoint(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "FRONTEND_DIST_DIR": str(tmp_path / "missing-dist"),
        }
    )
    client = app.test_client()
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {
        "status": "ok",
        "service": "rural-freight-backend",
    }

    root = client.get("/")
    assert root.status_code == 200
    assert root.get_json()["service"] == "rural-freight-backend"


def test_serves_built_frontend_when_dist_exists(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>Rural Freight App</body></html>")
    (dist / "manifest.webmanifest").write_text('{"name":"RuralFreight"}')

    app = create_app({"TESTING": True, "FRONTEND_DIST_DIR": str(dist)})
    client = app.test_client()

    root = client.get("/")
    assert root.status_code == 200
    assert b"Rural Freight App" in root.data

    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert b"RuralFreight" in manifest.data

    api_missing = client.get("/api/does-not-exist")
    assert api_missing.status_code == 404
    assert api_missing.get_json() == {"error": "Not found"}
