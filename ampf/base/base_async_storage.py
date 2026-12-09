"""Base class for storage implementations which store Pydantic objects"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Awaitable, Callable, Coroutine
from inspect import isawaitable
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from ampf.base.base_async_query import BaseAsyncQuery
from ampf.base.base_storage import BaseStorage
from ampf.base.versioned_base_model import VersionedBaseModel, resolve_versioned_class

from .exceptions import KeyExistsException, KeyNotExistsException

_log = logging.getLogger(__name__)


class BaseAsyncStorage[T: BaseModel | VersionedBaseModel](ABC):
    """Base class for storage implementations which store Pydantic objects"""

    def __init__(
        self,
        collection_name: str,
        clazz: type[T],
        key: str | Callable[[T], str] | None = None,
        embedding_field_name: str = "embedding",
        embedding_search_limit: int = 5,
    ):
        self.collection_name = collection_name
        self.clazz = clazz
        if not key:
            key = BaseStorage._find_key_name(clazz)
        self.key = key
        self.embedding_field_name = embedding_field_name
        self.embedding_search_limit = embedding_search_limit

    @abstractmethod
    async def put(self, key: Any, value: T) -> None:
        """Store the value with the key"""

    @abstractmethod
    async def get(self, key: Any) -> T:
        """Get the value with the key"""

    @abstractmethod
    async def keys(self) -> AsyncIterator[str]:
        """Get all the keys"""
        yield "None"

    @abstractmethod
    async def delete(self, key: Any) -> None:
        """Delete the value with the key"""

    async def create(self, value: T) -> None:
        """Adds to collection a new element but only if such key doesn't already exist"""
        key = self.get_key(value)
        if await self.key_exists(key):
            raise KeyExistsException
        await self.put(key, value)

    async def patch(self, key: Any, patch_data: BaseModel | dict[str, Any]) -> T:
        """Patch the object with new data.

        Args:
            key: The key of the object to patch.
            patch_data: The data to patch the object with. Can be a Pydantic model or a dictionary.

        Returns:
            The patched object.
        """
        if isinstance(patch_data, BaseModel):
            patch_dict = patch_data.model_dump(exclude_unset=True, exclude_none=True, mode="json")
        else:
            patch_dict = patch_data

        async def apply_patch(data: T) -> T:
            merged_data = data.model_dump(mode="json")
            merged_data.update(patch_dict)
            return type(data).model_validate(merged_data)

        return await self.update_with(key, apply_patch)

    async def update_with(self, key: Any, updater: Callable[[T], Awaitable[T] | T]) -> T:
        """Patch the object using an updater function."""
        data = await self.get(key)
        updated_data = updater(data)
        if isawaitable(updated_data):
            updated_data = await updated_data

        await self.put(key, updated_data)
        return updated_data

    async def save(self, value: T) -> None:
        key = self.get_key(value)
        await self.put(key, value)

    def get_key(self, value: T) -> str:
        """Get the key for the value"""
        if self.key and isinstance(self.key, Callable):
            return str(self.key(value))
        elif self.key and isinstance(self.key, str):
            return str(getattr(value, self.key))
        else:
            raise ValueError("Key name or key function must be provided")

    async def drop(self) -> None:
        """Delete all the values"""
        async for key in self.keys():
            await self.delete(key)

    async def get_all(self, sort: Any = None) -> AsyncGenerator[T]:
        """Get all the values"""
        async for key in self.keys():
            yield await self.get(key)

    async def key_exists(self, key: Any) -> bool:
        try:
            await self.get(key)
            return True
        except KeyNotExistsException:
            return False

    async def is_empty(self) -> bool:
        """Is storage empty?"""
        async for _ in self.keys():
            return False
        return True

    async def find_nearest(self, embedding: list[float], limit: int | None = None) -> AsyncIterable[T]:
        """Finds the nearest knowledge base items to the given vector.

        Args:
            embedding: The vector to search for.
            limit: The maximum number of results to return.
        Returns:
            An iterator of the nearest items.
        """
        try:
            from sentence_transformers.util import cos_sim

            _log.warning("Embedding search is not optimized for performance.")
            _log.warning("Consider using a vector database for production.")

            limit = limit or self.embedding_search_limit
            ret: list[tuple[T, float]] = []
            async for item in self.get_all():
                em = getattr(item, self.embedding_field_name)
                if em:
                    similarity = cos_sim(embedding, em)
                    ret.append((item, similarity.item()))
            ret.sort(key=lambda x: x[1], reverse=True)
            for item in ret[:limit]:
                yield item[0]
        except ImportError:
            _log.error("The package `sentence_transformers` is not installed ")
            _log.error("Try: pip install ampf[huggingface]")

    def where(self, field: str, op: Literal["==", "!=", "<", "<=", ">", ">="], value: Any) -> BaseAsyncQuery[T]:
        raise NotImplementedError

    def to_storage(self, data: T) -> dict[str, Any] | Coroutine[Any, Any, dict[str, Any]]:
        if isinstance(data, VersionedBaseModel):
            return data.to_storage()
        else:
            return data.model_dump(by_alias=True, exclude_none=True, mode="json")

    def from_storage(self, data: dict[str, Any]) -> T | Coroutine[Any, Any, T]:
        real_cls = resolve_versioned_class(self.clazz, data)
        if issubclass(real_cls, VersionedBaseModel):
            ret = real_cls.from_storage(data)

            if ret.FORMAT_FLAGS.migrate_legacy_on_read and ret.CURRENT_VERSION != ret.v:

                async def save_and_return():
                    ret.v = ret.CURRENT_VERSION
                    await self.save(ret)
                    return ret

                return save_and_return()
            return ret
        try:
            return real_cls.model_validate(data)
        except ValidationError:
            _log.debug("Real class: %s", real_cls.__name__ if real_cls else "None")
            _log.debug("Data from storage:\n%r", data)
            raise
