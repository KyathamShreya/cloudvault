# CloudVault — Versioned File Backup & Recovery API

CloudVault is a Flask REST API prototype for storing files, keeping version history, checking file integrity with SHA-256, and restoring earlier versions. It uses SQLite for metadata and supports local filesystem storage by default, with an optional Azure Blob Storage adapter.

## Features
- Upload files and create subsequent versions using a stable `file_id`
- List stored files and inspect version history
- Download the latest or a selected version
- Restore an earlier version as a new latest version
- Verify SHA-256 after reading stored content
- Choose local or Azure Blob Storage through environment configuration
- Docker image and pytest API tests

## Run locally
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```
The API listens on `http://127.0.0.1:5000`. SQLite metadata and local objects are created under `instance/` by default.

## API
| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/api/files` | Upload a file; multipart field `file`; pass existing `file_id` to create a version |
| GET | `/api/files` | List files and latest versions |
| GET | `/api/files/{file_id}/versions` | List version metadata |
| GET | `/api/files/{file_id}/download?version=1` | Download latest or selected version |
| POST | `/api/files/{file_id}/restore/{version}` | Restore a version as a new version |
| DELETE | `/api/files/{file_id}` | Delete file metadata and stored versions |

Example:
```bash
curl -X POST -F "file=@./notes.txt" http://127.0.0.1:5000/api/files
curl -X POST -F "file_id=YOUR_FILE_ID" -F "file=@./notes-updated.txt" http://127.0.0.1:5000/api/files
```

## Optional Azure Blob Storage
Set `CLOUDVAULT_STORAGE=azure`, `AZURE_STORAGE_CONNECTION_STRING`, and optionally `AZURE_STORAGE_CONTAINER` (defaults to `cloudvault`). The adapter creates the container if it does not exist.

## Docker
```bash
docker build -t cloudvault .
docker run --rm -p 5000:5000 -v cloudvault-data:/app/instance cloudvault
```

## Tests
```bash
pytest -q
```
Tests use an in-memory storage adapter and temporary SQLite database. Run them locally to verify the current environment.

## Scope and security notes
This is a learning/portfolio prototype, not a production cloud-drive service. It does not yet implement user authentication/authorization, encryption/key management, malware scanning, quotas, audit logging, rate limiting, or multi-tenant isolation. The Azure adapter is configurable but requires credentials and a live Azure account for an integration test. Do not store sensitive files in this prototype.
