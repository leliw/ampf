import asyncio
import json
import logging
import mimetypes
import os
from collections.abc import AsyncGenerator, Awaitable, Callable
from pathlib import Path
from typing import override
from warnings import deprecated

import aiofiles

from ampf.base.blob_model import BaseBlobMetadata
from ampf.base.exceptions import KeyExistsException, KeyNotExistsException

from ..base import Blob, BlobHeader
from ..base.base_async_blob_storage import BaseAsyncBlobStorage

_log = logging.getLogger(__name__)


class LocalAsyncBlobStorage[T: BaseBlobMetadata](BaseAsyncBlobStorage[T]):
    chunk_size = 1024 * 1024  # 1MB

    def __init__(
        self,
        collection_name: str,
        metadata_type: type[T] = BaseBlobMetadata,
        content_type: str | None = None,
        root_path: Path | None = None,
    ):
        self.collection_name = collection_name
        self.clazz = metadata_type
        self.base_path = (
            Path(root_path / collection_name) if root_path else Path(collection_name)
        )
        self.content_type = content_type
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.transaction_lock = asyncio.Lock()

    def _get_storage_path(self, key: str) -> Path:
        """Resolve a key and ensure its path stays inside the storage directory."""
        base_path = self.base_path.resolve()
        path = (base_path / key.lstrip("/")).resolve()
        if path == base_path or not path.is_relative_to(base_path):
            raise ValueError(f"Invalid blob key: {key!r}")
        return path

    def _get_meta_path(self, key: str) -> Path:
        # Validate the original key as well as the metadata path (including symlinks).
        self._get_storage_path(key)
        path = self._get_storage_path(f"{key}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _find_data_path(self, key: str) -> Path | None:
        """Find data file path for the given key.

        This method searches for:
        1. A file named exactly `key` (e.g., 'mydata' or 'archive.tar').
        2. Files matching `key.*` (e.g., 'mydata.txt', 'archive.tar.gz').

        In second case, `.json` file is ignored as it is considered metadata.
        The direct match (case 1) is prioritized if found and valid.
        """
        # Check for a direct match (e.g., file named 'key' or 'key.original_ext')
        exact_match_path = self._get_storage_path(key)
        if exact_match_path.is_file():
            return exact_match_path

        # If no direct match, or if the direct match was a .json file or not a file,
        # search for files with the key name plus an additional extension (e.g., key.ext)
        # glob() requires a relative pattern; validate and normalize the key first.
        normalized_path = self._get_storage_path(key)
        if not normalized_path.parent.is_dir():
            return None
        matches_with_extension = [
            self._get_storage_path(str(candidate.relative_to(self.base_path.resolve())))
            for candidate in normalized_path.parent.iterdir()
            if candidate.name.startswith(f"{normalized_path.name}.")
            and candidate.suffix != ".json"
        ]

        valid_extended_matches = [
            m for m in matches_with_extension if m.is_file() and m.suffix != ".json"
        ]
        return valid_extended_matches[0] if valid_extended_matches else None

    def _generate_data_path(self, key: str, content_type: str | None) -> Path:
        """Generate a data path with appropriate extension."""
        self._get_storage_path(key)
        ext = mimetypes.guess_extension(content_type or "")
        ext = ext or ""  # fallback to no extension
        if ext == ".json":
            ext = "._json"  # JSON extension is used by metadatafile
        if ext and key.endswith(ext):
            key = key[: -len(ext)]
        return self._get_storage_path(f"{key}{ext}")

    @override
    async def upload_async(self, blob: Blob[T]) -> None:
        data_path = self._generate_data_path(blob.name, blob.metadata.content_type)
        meta_path = self._get_meta_path(blob.name)
        os.makedirs(data_path.parent, exist_ok=True)

        async def write_data():
            try:
                if (
                    blob._data
                    and blob._data.name
                    and Path(blob._data.name) == data_path
                ):
                    return  # This is the same file
            except (AttributeError, TypeError):
                pass
            async with aiofiles.open(data_path, "wb") as f:
                async for chunk in blob.stream():
                    await f.write(chunk)
                await f.flush()
            # with open(data_path, "wb") as f:
            #     with blob.data() as data:
            #         shutil.copyfileobj(data, f)

        async def write_meta():
            async with aiofiles.open(meta_path, "w", encoding="utf-8") as f:
                await f.write(blob.metadata.model_dump_json())

        await asyncio.gather(write_data(), write_meta())

    @override
    async def download_async(self, key: str) -> Blob[T]:
        meta_path = self._get_meta_path(key)
        data_path = self._find_data_path(key)

        if data_path and self.clazz is BaseBlobMetadata and not meta_path.exists():
            metadata = BaseBlobMetadata.from_filename(data_path.name)
        elif not data_path or (self.clazz and not meta_path.exists()):
            raise KeyNotExistsException(self.collection_name, self.clazz, key)
        else:
            metadata = await self.get_metadata(key)
        f = await asyncio.to_thread(open, data_path, "rb")
        return Blob[T](name=key, metadata=metadata, data=f)  # type: ignore

    @override
    def delete(self, key: str) -> None:
        data_path = self._find_data_path(key)
        meta_path = self._get_meta_path(key)

        if data_path and data_path.exists():
            data_path.unlink()
            if meta_path.exists():
                meta_path.unlink()
        else:
            raise KeyNotExistsException(self.collection_name, self.clazz, key)

    @override
    def exists(self, key: str) -> bool:
        data_path = self._find_data_path(key)
        return data_path is not None and self._get_meta_path(key).exists()

    @override
    async def list_blobs(
        self, prefix: str | None = None
    ) -> AsyncGenerator[BlobHeader[T]]:
        # Use rglob to recursively find all .json files in the directory tree.
        for meta_file in self.base_path.rglob("*.json"):
            # Calculate the key by making the path relative to the base_path
            # and removing the .json suffix.
            key = str(meta_file.relative_to(self.base_path))[:-5]

            if prefix and not key.startswith(prefix):
                continue
            metadata = await self.get_metadata(key)
            yield BlobHeader(name=key, metadata=metadata)

    @override
    async def get_metadata(self, name: str) -> T:
        if not self.clazz:
            raise ValueError("clazz must be set")
        meta_path = self._get_meta_path(name)
        try:
            async with aiofiles.open(meta_path, "r", encoding="utf-8") as f:
                meta_raw = json.loads(await f.read())
            if "metadata" in meta_raw:
                return self.clazz.model_validate(meta_raw["metadata"])  # type: ignore
            else:
                return self.clazz.model_validate(meta_raw)  # type: ignore
        except FileNotFoundError:
            raise KeyNotExistsException

    @override
    async def put_metadata(self, name: str, metadata: T) -> None:
        meta_path = self._get_meta_path(name)
        os.makedirs(meta_path.parent, exist_ok=True)
        async with aiofiles.open(meta_path, "w", encoding="utf-8") as f:
            await f.write(metadata.model_dump_json())

    @override
    async def _upsert_transactional(
        self,
        name: str,
        create_func: Callable[[str], Awaitable[Blob[T]]] | None = None,
        update_func: Callable[[Blob[T]], Awaitable[Blob[T]]] | None = None,
    ) -> None:
        async with self.transaction_lock:
            try:
                blob = await self.download_async(name)
                if update_func:
                    updated_blob = await update_func(blob)
                    await self.upload_async(updated_blob)
                else:
                    raise KeyExistsException(self.collection_name, self.clazz, name)
            except KeyNotExistsException:
                if not create_func:
                    raise
                created_blob = await create_func(name)
                await self.upload_async(created_blob)


@deprecated("Use LocalAsyncBlobStorage")
class LocalBlobAsyncStorage[T: BaseBlobMetadata](LocalAsyncBlobStorage[T]):
    pass
