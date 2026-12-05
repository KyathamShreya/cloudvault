"""CloudVault: versioned file backup and recovery REST API."""
from flask import Flask, jsonify, request, send_file
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import hashlib
import os

from .db import Database
from .storage import build_storage

def create_app(test_config=None, storage=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.getenv("CLOUDVAULT_DATABASE", "./instance/cloudvault.sqlite3"),
        MAX_CONTENT_LENGTH=50 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    db = Database(app.config["DATABASE"])
    blob_store = storage or build_storage()
    app.extensions["cloudvault_db"] = db
    app.extensions["cloudvault_storage"] = blob_store

    @app.get("/health")
    def health():
        return jsonify(status="ok", service="CloudVault")

    @app.post("/api/files")
    def upload_file():
        uploaded = request.files.get("file")
        if uploaded is None or not uploaded.filename:
            return jsonify(error="A file field with a filename is required"), 400
        data = uploaded.read()
        digest = hashlib.sha256(data).hexdigest()
        file_id = request.form.get("file_id") or str(uuid4())
        storage_key = str(uuid4())
        with db.connect() as conn:
            existing = conn.execute("SELECT id FROM files WHERE id=?", (file_id,)).fetchone()
            if existing is None:
                conn.execute("INSERT INTO files(id, filename) VALUES (?, ?)",
                             (file_id, Path(uploaded.filename).name))
                version = 1
            else:
                version = conn.execute(
                    "SELECT COALESCE(MAX(version),0)+1 AS n FROM versions WHERE file_id=?",
                    (file_id,)).fetchone()["n"]
        blob_store.put(storage_key, data)
        with db.connect() as conn:
            conn.execute("INSERT INTO versions(file_id, version, storage_key, sha256, size) VALUES(?,?,?,?,?)",
                         (file_id, version, storage_key, digest, len(data)))
        return jsonify(file_id=file_id, version=version, sha256=digest, size=len(data)), 201

    @app.get("/api/files")
    def list_files():
        with db.connect() as conn:
            rows = conn.execute("""SELECT f.id, f.filename, f.created_at,
                v.version, v.sha256, v.size, v.created_at AS version_created_at
                FROM files f JOIN versions v ON v.file_id=f.id
                WHERE v.version=(SELECT MAX(v2.version) FROM versions v2 WHERE v2.file_id=f.id)
                ORDER BY f.created_at DESC""").fetchall()
        return jsonify(files=[dict(row) for row in rows])

    @app.get("/api/files/<file_id>/versions")
    def list_versions(file_id):
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT version, sha256, size, created_at FROM versions WHERE file_id=? ORDER BY version DESC",
                (file_id,)).fetchall()
        if not rows:
            return jsonify(error="File not found"), 404
        return jsonify(file_id=file_id, versions=[dict(row) for row in rows])

    def retrieve(file_id, version=None):
        with db.connect() as conn:
            if version is None:
                return conn.execute(
                    "SELECT * FROM versions WHERE file_id=? ORDER BY version DESC LIMIT 1",
                    (file_id,)).fetchone()
            return conn.execute(
                "SELECT * FROM versions WHERE file_id=? AND version=?",
                (file_id, version)).fetchone()

    @app.get("/api/files/<file_id>/download")
    def download_file(file_id):
        version = request.args.get("version", type=int)
        row = retrieve(file_id, version)
        if row is None:
            return jsonify(error="File or version not found"), 404
        data = blob_store.get(row["storage_key"])
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            return jsonify(error="Integrity check failed"), 409
        with db.connect() as conn:
            file_row = conn.execute("SELECT filename FROM files WHERE id=?", (file_id,)).fetchone()
        return send_file(BytesIO(data), as_attachment=True, download_name=file_row["filename"])

    @app.post("/api/files/<file_id>/restore/<int:version>")
    def restore_version(file_id, version):
        source = retrieve(file_id, version)
        if source is None:
            return jsonify(error="File or version not found"), 404
        data = blob_store.get(source["storage_key"])
        digest = hashlib.sha256(data).hexdigest()
        if digest != source["sha256"]:
            return jsonify(error="Integrity check failed"), 409
        new_key = str(uuid4())
        blob_store.put(new_key, data)
        with db.connect() as conn:
            next_version = conn.execute(
                "SELECT COALESCE(MAX(version),0)+1 AS n FROM versions WHERE file_id=?",
                (file_id,)).fetchone()["n"]
            conn.execute("INSERT INTO versions(file_id, version, storage_key, sha256, size) VALUES(?,?,?,?,?)",
                         (file_id, next_version, new_key, digest, len(data)))
        return jsonify(file_id=file_id, restored_from=version,
                       new_version=next_version, sha256=digest), 201

    @app.delete("/api/files/<file_id>")
    def delete_file(file_id):
        with db.connect() as conn:
            rows = conn.execute("SELECT storage_key FROM versions WHERE file_id=?", (file_id,)).fetchall()
            if not rows:
                return jsonify(error="File not found"), 404
            conn.execute("DELETE FROM versions WHERE file_id=?", (file_id,))
            conn.execute("DELETE FROM files WHERE id=?", (file_id,))
        for row in rows:
            blob_store.delete(row["storage_key"])
        return "", 204

    return app
