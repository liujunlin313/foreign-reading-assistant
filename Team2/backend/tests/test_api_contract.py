from fastapi.testclient import TestClient
from app.main import app

def test_openapi_contains_core_paths():
    client = TestClient(app)
    schema = client.get("/openapi.json").json()
    assert "/api/v1/agent/tasks" in schema["paths"]
    assert "/api/v1/articles" in schema["paths"]
    assert "/api/v1/vocabulary" in schema["paths"]
