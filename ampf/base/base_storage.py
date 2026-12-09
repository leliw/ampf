"""Base class for storage implementations which store Pydantic objects"""

from __future__ import annotations

import copy
import logging
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from pydantic import BaseModel

from .base_query import OP, BaseQuery
from .exceptions import KeyExistsException
from .versioned_base_model import VersionedBaseModel


class BaseStorage[T: BaseModel | VersionedBaseModel](ABC):
    """Base class for storage implementations which store Pydantic objects"""

    _log = logging.getLogger(__name__)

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
        self.key = key or BaseStorage._find_key_name(clazz)
        self.embedding_field_name = embedding_field_name
        self.embedding_search_limit = embedding_search_limit

    @classmethod
    def _find_key_name(cls, clazz: type[T]) -> str:
        field_names = list(clazz.model_fields.keys())
        if "id" in field_names:
            return "id"
        elif "uuid" in field_names:
            return "uuid"
        elif "uid" in field_names:
            return "uid"
        else:
            return field_names[0]

    @abstractmethod
    def put(self, key: Any, value: T) -> None:
        """Store the value with the key"""

    @abstractmethod
    def get(self, key: Any) -> T:
        """Get the value with the key"""

    @abstractmethod
    def keys(self) -> Iterable[str]:
        """Get all the keys"""

    @abstractmethod
    def delete(self, key: Any) -> None:
        """Delete the value with the key"""

    def create(self, value: T) -> None:
        """Adds to collection a new element but only if such key doesn't already exist"""
        key = self.get_key(value)
        if self.key_exists(key):
            raise KeyExistsException
        self.put(key, value)

    def patch(self, key: Any, patch_data: BaseModel | dict[str, Any]) -> T:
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

        def apply_patch(data: T) -> T:
            merged_data = data.model_dump(mode="json")
            merged_data.update(patch_dict)
            return type(data).model_validate(merged_data)

        return self.update_with(key, apply_patch)

    def update_with(self, key: Any, updater: Callable[[T], T]) -> T:
        """Patch the object using an updater function."""
        data = self.get(key)
        updated_data = updater(data)

        self.put(key, updated_data)
        return updated_data

    def save(self, value: T) -> None:
        """Save the value in the storage. The key is calculated based on the value.
        If the key already exists, it will be overwritten.
        """
        key = self.get_key(value)
        self.put(key, value)

    def get_key(self, value: T) -> str:
        """Get the key for the value"""
        if self.key and isinstance(self.key, Callable):
            return str(self.key(value))
        elif self.key and isinstance(self.key, str):
            return str(getattr(value, self.key))
        else:
            raise ValueError("Key name or key function must be provided")

    def drop(self) -> None:
        """Delete all the values"""
        for key in self.keys():
            self.delete(key)

    def get_all(self, sort: Any = None) -> Iterator[T]:
        """Get all the values"""
        for key in self.keys():
            yield self.get(key)

    def key_exists(self, needle: Any) -> bool:
        """Check if the key exists"""
        needle = str(needle)
        for key in self.keys():
            if needle == key:
                return True
        return False

    def is_empty(self) -> bool:
        """Is storage empty?"""
        for _ in self.keys():
            return False
        return True

    def count(self) -> int:
        return len(list(self.keys()))

    def create_collection(
        self,
        parent_key: str,
        collection_name: str,
        clazz: type[T],
        key: str | Callable[[T], str] | None = None,
    ) -> BaseStorage[T]:
        new_collection_name = f"{self.collection_name}/{parent_key}/{collection_name}"
        return self.__class__(new_collection_name, clazz, key=key)

    def find_nearest(self, embedding: list[float], limit: int | None = None) -> Iterator[T]:
        """Finds the nearest knowledge base items to the given vector.

        Args:
            embedding: The vector to search for.
            limit: The maximum number of results to return.
        Returns:
            An iterator of the nearest items.
        """
        try:
            from sentence_transformers.util import cos_sim

            self._log.warning("Embedding search is not optimized for performance.")
            self._log.warning("Consider using a vector database for production.")

            limit = limit or self.embedding_search_limit
            ret: list[tuple[T, float]] = []
            for item in self.get_all():
                em = getattr(item, self.embedding_field_name)
                if em:
                    similarity = cos_sim(embedding, em)
                    ret.append((item, similarity.item()))
            ret.sort(key=lambda x: x[1], reverse=True)
            for item in ret[:limit]:
                yield item[0]
        except ImportError:
            self._log.error("The package `sentence_transformers` is not installed")
            self._log.error("Try: pip install ampf[huggingface]")

    @abstractmethod
    def where(self, field: str, op: OP, value: Any) -> BaseQuery[T]:
        pass

    def using_class[U: BaseModel](self, clazz: type[U]) -> BaseStorage[U]:
        duplicate: BaseStorage[U] = copy.copy(self)  # type: ignore
        duplicate.clazz = clazz
        return duplicate

    def to_storage(self, data: T) -> dict[str, Any]:
        if isinstance(data, VersionedBaseModel):
            return data.to_storage()
        else:
            return data.model_dump(by_alias=True, exclude_none=True, mode="json")

    def from_storage(self, data: dict[str, Any]) -> T:
        if issubclass(self.clazz, VersionedBaseModel):
            return self.clazz.from_storage(data)
        else:
            return self.clazz.model_validate(data)
