from pathlib import Path

from app.core.config import Settings
from app.core.security import Hasher
from app.core.storage import ObjectStorage
from app.integrations.storage.local import LocalStorage
from app.integrations.storage.s3 import S3Storage, build_s3_client


def build_storage(settings: Settings, hasher: Hasher) -> ObjectStorage:
    if settings.storage_backend == "local":
        return LocalStorage(
            Path(settings.storage_local_dir),
            api_public_url=settings.api_public_url,
            signing_key=hasher.digest("storage-signing"),
            public_base_url=settings.storage_public_base_url,
        )
    assert (
        settings.s3_access_key_id
        and settings.s3_secret_access_key
        and settings.storage_public_base_url
    )
    return S3Storage(
        build_s3_client(
            endpoint_url=settings.s3_endpoint_url,
            region=settings.s3_region,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
        ),
        public_bucket=settings.s3_public_bucket,
        private_bucket=settings.s3_private_bucket,
        public_base_url=settings.storage_public_base_url,
    )
