import asyncio
import logging
from collections.abc import AsyncGenerator, Generator
from contextlib import contextmanager
from io import BytesIO
from mimetypes import guess_file_type
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import Any, BinaryIO, Self
from urllib.parse import quote, unquote
from uuid import uuid4

from pydantic import BaseModel

_log = logging.getLogger(__name__)

try:
    from fastapi import UploadFile
except ImportError:
    type UploadFile = Any


type BlobData = BinaryIO | SpooledTemporaryFile


class BlobLocation(BaseModel):
    """Blob location, containing bucket and name."""

    bucket: str | None = None
    name: str


class BaseBlobMetadata(BaseModel):
    content_type: str = "application/octet-stream"
    filename: str | None = None
    generation: int | None = None

    @classmethod
    def create(cls, file: UploadFile) -> Self:
        if file.content_type is None or file.content_type in ["application/octet-stream", "video/vnd.dlna.mpeg-tts"]:
            return cls.from_filename(file.filename or "")
        else:
            return cls(filename=file.filename or None, content_type=file.content_type)

    @classmethod
    def from_filename(cls, filename: str) -> Self:
        ext = filename.split(".")[-1]
        if ext == "ts":
            content_type = "text/typescript"
        else:
            content_type, _ = guess_file_type(filename)
        content_type = content_type or "application/octet-stream"
        return cls(filename=filename or None, content_type=content_type)

    def model_dump_quoted(self) -> dict[str, Any]:
        quoted = {}
        for k, v in self.model_dump(exclude_none=True).items():
            if isinstance(v, str):
                quoted[k] = quote(v, safe="")
            else:
                quoted[k] = v
        return quoted

    @classmethod
    def model_validate_unquoted(
        cls, quoted_dict: dict[str, Any] | None = None, content_type: str | None = None, generation: int | None = None
    ) -> Self:
        unquoted = {}
        if quoted_dict:
            for k, v in quoted_dict.items():
                if isinstance(v, str):
                    unquoted[k] = unquote(v)
                else:
                    unquoted[k] = v
        if content_type is not None:
            unquoted["content_type"] = content_type
        if generation is not None:
            unquoted["generation"] = generation
        return cls.model_validate(unquoted, extra="ignore")


empty_blob_metadata = BaseBlobMetadata(content_type="")


class BlobCreate[T: BaseBlobMetadata]:
    def __init__(
        self,
        name: str | None = None,
        data: BlobData | None = None,
        content: bytes | str | None = None,
        metadata: T = empty_blob_metadata,
    ):
        self.name = name
        self.data = data
        self.content = content
        if metadata is empty_blob_metadata:
            self.metadata: T = BaseBlobMetadata(content_type="") # type: ignore
        else:
            self.metadata = metadata

    @classmethod
    def from_file(cls, path: Path, metadata: T = empty_blob_metadata, name: str | None = None) -> "BlobCreate[T]":
        if metadata is empty_blob_metadata:
            metadata = metadata.__class__.from_filename(path.name)
        file = open(path, "rb")  # noqa: SIM115
        return cls(name=name or path.name, data=file, metadata=metadata)

    @classmethod
    def from_upload_file(cls, file: UploadFile, metadata: T = empty_blob_metadata) -> "BlobCreate[T]":
        if metadata is empty_blob_metadata:
            metadata = metadata.__class__.create(file)
        return cls(data=file.file, metadata=metadata)

    @classmethod
    def from_content(
        cls, content: bytes | str, content_type: str = "application/octet-stream"
    ) -> "BlobCreate[BaseBlobMetadata]":
        return BlobCreate[BaseBlobMetadata](content=content, metadata=BaseBlobMetadata(content_type=content_type))


class BlobError(ValueError):
    def __init__(self):
        super().__init__("Provide either 'data' or 'content', but not both")


class Blob[T: BaseBlobMetadata]:
    """Blob, containing data and metadata. Data can be a file-like object or bytes. Metadata is optional."""

    def __init__(
        self,
        name: str,
        data: BlobData | None = None,
        content: bytes | str | None = None,
        content_type: str | None = None,
        metadata: T = empty_blob_metadata,
    ):
        self.name = name
        if metadata is empty_blob_metadata:
            if content_type:
                metadata = metadata.__class__(content_type=content_type)
            else:
                metadata = metadata.__class__()
        elif metadata and content_type:
            metadata.content_type = content_type
        self.metadata: T = metadata
        self._data: BlobData | None = data
        self._content: bytes | None = None
        if content is not None:
            self._content = content.encode() if isinstance(content, str) else content
        if data is None and content is None:
            raise BlobError()
        if data is not None and content is not None:
            raise BlobError()

    @property
    def content_type(self) -> str:
        return self.metadata.content_type

    @classmethod
    def create(cls, value_create: BlobCreate[T], metadata: T | None = None) -> "Blob[T]":
        if metadata:
            if value_create.metadata.content_type:
                metadata.content_type = value_create.metadata.content_type
        else:
            metadata = value_create.metadata
        return cls(
            name=value_create.name or str(uuid4()),
            data=value_create.data,
            content=value_create.content,
            metadata=metadata,
        )

    @classmethod
    def from_file(cls, path: Path, metadata: T = empty_blob_metadata, name: str | None = None) -> "Blob[T]":
        return cls.create(BlobCreate.from_file(path, metadata, name=name))

    @classmethod
    def from_upload_file(cls, file: UploadFile, metadata: T = empty_blob_metadata) -> "Blob[T]":
        return cls.create(BlobCreate.from_upload_file(file, metadata))

    @contextmanager
    def data(self) -> Generator[BlobData]:
        if self._data is None:
            if self._content is not None:
                data = BytesIO(self._content)
            else:
                raise BlobError()
        else:
            data = self._data
            data.seek(0)
        yield data
        data.close()
        self._data = None

    @property
    def content(self) -> bytes:
        if self._content is not None:
            return self._content
        else:
            with self.data() as data:
                self._content = data.read()
            self._data = None
            return self._content

    @content.setter
    def content(self, v: bytes | str):
        if self._data is not None:
            raise BlobError()
        else:
            self._content = v.encode() if isinstance(v, str) else v

    async def stream(self, chunk_size=1024 * 1024) -> AsyncGenerator[bytes]:
        if self._content is not None:
            # If content is already loaded in memory, yield chunks from it
            for i in range(0, len(self._content), chunk_size):
                yield self._content[i : i + chunk_size]
            return
        else:
            with self.data() as data:
                while True:
                    # data.read() jest synchroniczne, więc delegujemy do wątku
                    chunk = await asyncio.to_thread(data.read, chunk_size)
                    if not chunk:
                        break
                    yield chunk


class BlobHeader[T: BaseBlobMetadata](BaseModel):
    """Header for a blob, containing metadata."""

    name: str
    metadata: T

    @classmethod
    def create(cls, blob: Blob[T]):
        return cls(name=blob.name, metadata=blob.metadata)
