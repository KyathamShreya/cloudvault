import io
import pytest
from cloudvault import create_app

class MemoryStorage:
    def __init__(self): self.objects = {}
    def put(self, key, data): self.objects[key] = data
    def get(self, key): return self.objects[key]
    def delete(self, key): self.objects.pop(key, None)

@pytest.fixture()
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db")}, storage=MemoryStorage())
    return app.test_client()

def test_health(client):
    assert client.get("/health").json["status"] == "ok"

def test_upload_versions_and_restore(client):
    first = client.post("/api/files", data={"file": (io.BytesIO(b"v1"), "notes.txt")}, content_type="multipart/form-data")
    assert first.status_code == 201
    file_id = first.json["file_id"]
    second = client.post("/api/files", data={"file_id": file_id, "file": (io.BytesIO(b"v2"), "notes.txt")}, content_type="multipart/form-data")
    assert second.json["version"] == 2
    versions = client.get(f"/api/files/{file_id}/versions")
    assert [v["version"] for v in versions.json["versions"]] == [2, 1]
    restored = client.post(f"/api/files/{file_id}/restore/1")
    assert restored.status_code == 201
    assert restored.json["new_version"] == 3

def test_download_latest(client):
    uploaded = client.post("/api/files", data={"file": (io.BytesIO(b"payload"), "data.bin")}, content_type="multipart/form-data")
    response = client.get(f"/api/files/{uploaded.json['file_id']}/download")
    assert response.status_code == 200
    assert response.data == b"payload"

def test_missing_file(client):
    assert client.get("/api/files/not-real/versions").status_code == 404
