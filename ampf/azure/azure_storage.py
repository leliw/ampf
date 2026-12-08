from collections.abc import Callable, Iterable, Iterator
from typing import Any, cast, override

from azure.cosmos import ContainerProxy, DatabaseProxy, PartitionKey
from azure.cosmos.exceptions import CosmosResourceExistsError, CosmosResourceNotFoundError
from pydantic import BaseModel

from ampf.base import BaseQuery, BaseStorage, VersionedBaseModel
from ampf.base.base_query import OP
from ampf.base.exceptions import KeyExistsException


class AzureStorage[T: BaseModel | VersionedBaseModel](BaseStorage[T]):
    def __init__(
        self,
        collection_name: str,
        clazz: type[T],
        database: Callable[[], DatabaseProxy] | DatabaseProxy,
        key: str | Callable[[T], str] | None = None,
    ):
        if isinstance(key, Callable):
            raise TypeError
        super().__init__(collection_name=collection_name, clazz=clazz, key=key)
        self.key: str = self.key
        if isinstance(database, DatabaseProxy):
            self._database = database
            self.get_database = lambda: database
        elif isinstance(database, Callable):
            self._database = None
            self.get_database = database
        else:
            raise TypeError
        self._container: ContainerProxy | None = None

    @property
    def database(self) -> DatabaseProxy:
        if not self._database:
            if self.get_database:
                self._database = self.get_database()
            else:
                raise RuntimeError
        return self._database

    @property
    def container(self) -> ContainerProxy:
        if self._container is None:
            self._container = self.database.create_container_if_not_exists(
                id=self.collection_name,
                partition_key=PartitionKey(path="/id"),
            )
        return self._container

    @staticmethod
    def _normalize_key(key: Any) -> str:
        if key is None:
            raise ValueError("Cosmos DB document id cannot be None")
        key = str(key)
        if not key:
            raise ValueError("Cosmos DB document id cannot be empty")
        if any(char in key for char in ("/", "\\", "?", "#")):
            raise ValueError("Cosmos DB document id cannot contain '/', '\\', '?' or '#'")
        if len(key.encode("utf-8")) > 1023:
            raise ValueError("Cosmos DB document id cannot exceed 1023 UTF-8 bytes")
        return key

    @override
    def to_storage(self, data: T) -> dict[str, Any]:
        key = self._normalize_key(self.get_key(data))
        if isinstance(data, VersionedBaseModel):
            document = dict(data.to_storage())
        else:
            document = data.model_dump(mode="json", by_alias=True, exclude_none=True)
        document_id = document.get("id")
        if document_id is not None and self._normalize_key(document_id) != key:
            raise ValueError
        document["id"] = key
        return document

    @override
    def create(self, value: T) -> None:
        document = self.to_storage(value)
        try:
            self.container.create_item(document)
        except CosmosResourceExistsError:
            raise KeyExistsException

    @override
    def put(self, key: Any, value: T) -> None:
        old_key = self._normalize_key(key)
        document = self.to_storage(value)
        new_key = document["id"]
        if old_key == new_key:
            self.container.upsert_item(body=document)
        else:
            try:
                self.container.create_item(document)
                self.container.delete_item(item=old_key, partition_key=old_key)
            except CosmosResourceExistsError:
                raise KeyExistsException
            except CosmosResourceNotFoundError:
                pass

    @override
    def get(self, key: Any) -> T:
        key = self._normalize_key(key)
        try:
            document = self.container.read_item(item=key, partition_key=key)
        except CosmosResourceNotFoundError as exc:
            raise KeyError(key) from exc
        return self.from_storage(document)

    @override
    def keys(self) -> Iterable[str]:
        for k in self.container.query_items(
            query="SELECT VALUE c.id FROM c",
            enable_cross_partition_query=True,
        ):
            if isinstance(k, dict):
                key = k.get(self.key)
            else:
                key = k
            if key is not None:
                yield key

    @override
    def delete(self, key: Any) -> None:
        key = self._normalize_key(key)
        try:
            self.container.delete_item(item=key, partition_key=key)
        except CosmosResourceNotFoundError as exc:
            raise KeyError(key) from exc

    @override
    def get_all(self, sort: Any = None) -> Iterator[T]:
        if sort is not None:
            raise NotImplementedError("Sorting is not implemented by this adapter")
        rows = self.container.query_items(query="SELECT VALUE c FROM c", enable_cross_partition_query=True)
        for data in rows:
            yield self.from_storage(data)

    @override
    def key_exists(self, needle: Any) -> bool:
        key = self._normalize_key(needle)
        try:
            self.container.read_item(item=key, partition_key=key)
        except CosmosResourceNotFoundError:
            return False

        return True

    @override
    def count(self) -> int:
        rows = self.container.query_items(query="SELECT VALUE COUNT(1) FROM c", enable_cross_partition_query=True)
        return cast(int, next(iter(rows), 0))

    @override
    def is_empty(self) -> bool:
        rows = self.container.query_items(query="SELECT TOP 1 VALUE c.id FROM c", enable_cross_partition_query=True)
        return next(iter(rows), None) is None

    @override
    def drop(self) -> None:
        for key in list(self.keys()):
            try:
                self.delete(key)
            except KeyError:
                # Another process may already have deleted this document.
                pass

    @override
    def where(self, field: str, op: OP, value: Any) -> BaseQuery[T]:
        raise NotImplementedError
