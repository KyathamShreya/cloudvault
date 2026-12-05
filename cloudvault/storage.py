"""Storage backends for CloudVault."""
from pathlib import Path
import os

class LocalStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("Invalid storage key")
        return path

    def put(self, key: str, data: bytes) -> None:
        self._path(key).write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

class AzureBlobStorage:
    """Optional Azure adapter; requires azure-storage-blob and a connection string."""
    def __init__(self, connection_string: str, container: str):
        from azure.storage.blob import BlobServiceClient
        service = BlobServiceClient.from_connection_string(connection_string)
        self.container = service.get_container_client(container)
        try:
            self.container.create_container()
        except Exception as exc:
            if "ContainerAlreadyExists" not in str(exc):
                raise

    def put(self, key: str, data: bytes) -> None:
        self.container.upload_blob(key, data, overwrite=True)

    def get(self, key: str) -> bytes:
        return self.container.download_blob(key).readall()

    def delete(self, key: str) -> None:
        self.container.delete_blob(key, delete_snapshots="include")

def build_storage():
    backend = os.getenv("CLOUDVAULT_STORAGE", "local").lower()
    if backend == "azure":
        connection = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        container = os.getenv("AZURE_STORAGE_CONTAINER", "cloudvault")
        if not connection:
            raise RuntimeError("AZURE_STORAGE_CONNECTION_STRING is required for Azure storage")
        return AzureBlobStorage(connection, container)
    return LocalStorage(os.getenv("CLOUDVAULT_LOCAL_DIR", "./instance/objects"))
