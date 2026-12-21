import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import override
from urllib.parse import quote, unquote

import google.auth.exceptions
import google.auth.transport.requests
import httpx2
from google.api_core import exceptions
from google.cloud import storage

from ampf.base.base_async_blob_storage import BaseAsyncBlobStorage
from ampf.base.blob_model import BaseBlobMetadata, Blob, BlobHeader
from ampf.base.exceptions import KeyExistsException, KeyNotExistsException

from .gcp_base_blob_storage import GcpBaseBlobStorage

_log = logging.getLogger(__name__)


class GcpAsyncBlobStorage[T: BaseBlobMetadata](GcpBaseBlobStorage, BaseAsyncBlobStorage):
    chunk_size = 1024 * 1024  # 1MB

    def __init__(
        self,
        bucket_name: str,
        collection_name: str | None = None,
        clazz: type[T] = BaseBlobMetadata,
        content_type: str = "text/plain",
        storage_client: storage.Client | None = None,
        httpx_async_client: httpx2.AsyncClient | None = None,
    ):
        BaseAsyncBlobStorage.__init__(self, collection_name, clazz, content_type)
        GcpBaseBlobStorage.__init__(self, bucket_name, collection_name, clazz, content_type, storage_client)
        self.clazz: type[T] = clazz
        self._httpx_async_client = httpx_async_client or httpx2.AsyncClient()
        self.max_retries_per_transaction = 5

        scopes = ["https://www.googleapis.com/auth/cloud-platform"]
        self._creds, _ = google.auth.default(scopes=scopes)
        self._auth_request = google.auth.transport.requests.Request()

    async def _get_signed_url(
        self,
        name: str,
        method: str,
        content_type: str | None = None,
        expiration: int = 3600,
        headers: dict[str, str] | None = None,
        query_parameters: dict | None = None,
    ) -> str:
        """Generates a signed URL for the given key.

        Args:
            name: The name identifying the blob.
            method: The HTTP method for which the URL will be used (e.g., "GET", "PUT", "DELETE").
            content_type: The content type of the blob (optional, used for PUT requests).
            expiration: The expiration time of the signed URL in seconds (default is 3600 seconds, or 1 hour).
            headers: Additional headers to include in the signed URL (optional).
            query_parameters: Additional query parameters to include in the signed URL (optional).

        Returns:
            The signed URL.
        """
        if not self._creds.valid:
            try:
                await asyncio.to_thread(self._creds.refresh, self._auth_request)
            except google.auth.exceptions.RefreshError as e:
                _log.error("Failed to refresh GCP credentials %s", e)
        service_account_email = getattr(self._creds, "service_account_email", None)
        access_token = self._creds.token

        blob = self._get_blob(name.removeprefix("./"))
        signed_url = blob.generate_signed_url(
            version="v4",
            expiration=expiration,
            method=method,
            content_type=content_type,
            headers=headers,
            query_parameters=query_parameters,
            service_account_email=service_account_email,
            access_token=access_token,
        )
        return signed_url

    @override
    async def upload_async(self, blob: Blob[T]) -> None:
        """Uploads binary data to the storage.

        Args:
            blob: The blob object containing data and metadata to upload.
        """
        headers = self._prepare_metadata_headers(blob.metadata)
        signed_url = await self._get_signed_url(blob.name, "PUT", headers=headers)
        response = await self._httpx_async_client.put(signed_url, content=blob.stream(), headers=headers)
        response.raise_for_status()

    @override
    async def download_async(self, name: str) -> Blob[T]:
        """Downloads binary data based on the blob key.

        Args:
            name: The name identifying the blob to download.

        Returns:
            The downloaded blob object.
        """
        signed_url = await self._get_signed_url(name, "GET")
        response = await self._httpx_async_client.get(signed_url)
        if response.status_code == 404:
            raise KeyNotExistsException(self.collection_name, self.clazz, name)
        response.raise_for_status()
        metadata = self._parse_metadata(response)
        return Blob[T](name=name, content=response.content, metadata=metadata)

    @override
    async def delete_async(self, name: str) -> None:
        """Deletes a blob with the given name.

        Args:
            name: The name of the blob to delete.
        """
        signed_url = await self._get_signed_url(name, "DELETE")
        response = await self._httpx_async_client.delete(signed_url)
        if response.status_code == 404:
            raise KeyNotExistsException(self.collection_name, self.clazz, name)
        response.raise_for_status()

    @override
    async def names(self, prefix: str | None = None) -> AsyncGenerator[str]:
        prefix = self.get_full_name(prefix or "")
        col_name_len = len(self.collection_name) + 1 if self.collection_name else 0
        for blob in self._bucket.list_blobs(prefix=prefix):
            yield blob.name[col_name_len:]

    @override
    async def list_blobs(self, prefix: str | None = None) -> AsyncGenerator[BlobHeader[T]]:
        """Returns a list of blob headers, optionally filtered by a prefix.

        Args:
            prefix: The prefix to filter the blobs by.

        Returns:
            A list of blob headers.
        """
        prefix = self.get_full_name(prefix or "")
        col_name_len = len(self.collection_name) + 1 if self.collection_name else 0
        for blob in self._bucket.list_blobs(prefix=prefix):
            try:
                metadata = self.clazz.model_validate_unquoted(blob.metadata or {}, blob.content_type, blob.generation)
                yield BlobHeader(name=blob.name[col_name_len:], metadata=metadata)
            except Exception as e:  # noqa: BLE001
                _log.warning("Failed to parse metadata for blob '%s': %s", blob.name, e)

    @override
    async def _upsert_transactional(
        self,
        name: str,
        create_func: Callable[[str], Awaitable[Blob[T]]],
        update_func: Callable[[Blob[T]], Awaitable[Blob[T]]],
    ) -> None:
        for attempt in range(self.max_retries_per_transaction):
            try:
                try:
                    blob = await self.download_async(name)
                    generation_to_match = blob.metadata.generation
                    if generation_to_match is None:
                        raise RuntimeError("Generation not found in metadata")
                    if update_func:
                        # Apply the user-defined update/creation logic
                        new_blob = await update_func(blob)
                    else:
                        raise KeyExistsException(self.collection_name, self.clazz, name)
                except (exceptions.NotFound, KeyNotExistsException):
                    if not create_func:
                        raise KeyNotExistsException(self.collection_name, self.clazz, name)
                    # Blob does not exist, prepare to create it
                    generation_to_match = 0
                    new_blob = await create_func(name)

                # Perform the conditional upload
                headers = self._prepare_metadata_headers(new_blob.metadata)
                query_parameters = {"ifGenerationMatch": str(generation_to_match)}
                # According to documentation it should be query parameter but header works !!!
                headers["x-goog-if-generation-match"] = str(generation_to_match)
                signed_url = await self._get_signed_url(
                    new_blob.name, "PUT", headers=headers, query_parameters=query_parameters
                )
                response = await self._httpx_async_client.put(signed_url, content=new_blob.stream(), headers=headers)
                if response.status_code == 412:
                    raise exceptions.PreconditionFailed(response.reason_phrase)
                response.raise_for_status()

                return  # Success

            except exceptions.PreconditionFailed:
                _log.warning(
                    f"Precondition failed on attempt {attempt + 1} for blob '{name}', generation: {generation_to_match}. Retrying..."
                )
                if attempt == self.max_retries_per_transaction - 1:
                    raise  # Re-raise after the last attempt
                await asyncio.sleep(0.1 * (2**attempt))  # Exponential backoff

    async def put_metadata(self, name: str, metadata: T) -> None:
        """Puts metadata for a blob.

        Args:
            name: The name of the blob.
            metadata: The metadata to put.
        """
        blob = self._get_blob(name)
        blob.metadata = metadata.model_dump_quoted()
        blob.patch()

    async def get_metadata(self, name: str) -> T:
        """Gets metadata for a blob.

        Args:
            name: The name of the blob.

        Returns:
            The metadata of the blob.
        """
        signed_url = await self._get_signed_url(name, "GET")
        response = await self._httpx_async_client.head(signed_url)
        if response.status_code == 404:
            raise KeyNotExistsException(self.collection_name, self.clazz, name)
        response.raise_for_status()
        return self._parse_metadata(response)

    def _parse_metadata(self, response: httpx2.Response) -> T:
        headers_dict = dict(response.headers)
        metadata = {}
        for key, value in headers_dict.items():
            if key.startswith("x-goog-meta-"):
                metadata[key.removeprefix("x-goog-meta-")] = unquote(value)
            else:
                match key:
                    case "content-type":
                        metadata["content_type"] = value
                    case "x-goog-generation":
                        metadata["generation"] = int(value)
                    case _:
                        pass
        return self.clazz.model_validate(metadata, extra="ignore")

    def _prepare_metadata_headers(self, metadata: T | None = None) -> dict:
        if metadata:
            headers = {}
            for key, value in metadata.model_dump(exclude_unset=True, by_alias=False).items():
                match key:
                    case "content_type":
                        headers["content-type"] = str(value)
                    case "generation":
                        headers["x-goog-generation"] = str(value)
                    case _:
                        headers[f"x-goog-meta-{key}"] = quote(str(value), "")
        else:
            headers = {"Content-Type": self.content_type}
        return headers
