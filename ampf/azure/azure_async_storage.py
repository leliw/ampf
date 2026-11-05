from asyncio import Lock
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from inspect import isawaitable
from typing import Any, cast, override

from azure.cosmos import PartitionKey
from azure.cosmos.aio import ContainerProxy, DatabaseProxy
from azure.cosmos.exceptions import (
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)
from pydantic import BaseModel

from ampf.base.base_async_query import BaseAsyncQuery
from ampf.base.base_async_storage import BaseAsyncStorage
from ampf.base.base_query import OP
from ampf.base.exceptions import KeyExistsException
from ampf.base.versioned_base_model import VersionedBaseModel

from .azure_storage import AzureStorage


class AzureAsyncStorage[T: BaseModel | VersionedBaseModel](BaseAsyncStorage[T]):
    """Async Cosmos DB storage with document ids used as partition keys.

    The database may be an aio DatabaseProxy or a lazy (sync or async) factory.
    Access the lazy resources with ``await storage.database`` and
    ``await storage.container``. The caller owns and closes the CosmosClient.
    """

    def __init__(
        self,
        collection_name: str,
        clazz: type[T],
        database: DatabaseProxy
        | Callable[[], DatabaseProxy | Awaitable[DatabaseProxy]],
        key: str | Callable[[T], str] | None = None,
    ):
        if isinstance(key, Callable):
            raise TypeError("Callable keys are not supported by this adapter")
        super().__init__(collection_name=collection_name, clazz=clazz, key=key)
        self.key: str = cast(str, self.key)
        if isinstance(database, DatabaseProxy):
            self._database: DatabaseProxy | None = database
            self.get_database = lambda: database
        elif isinstance(database, Callable):
            self._database = None
            self.get_database = database
        else:
            raise TypeError("database must be an aio DatabaseProxy or a factory")
        self._container: ContainerProxy | None = None
        self._database_lock = Lock()
        self._container_lock = Lock()

    @property
    async def database(self) -> DatabaseProxy:
        if self._database is None:
            async with self._database_lock:
                if self._database is None:
                    database = self.get_database()
                    if isawaitable(database):
                        database = await database
                    self._database = database
        return self._database

    @property
    async def container(self) -> ContainerProxy:
        if self._container is None:
            async with self._container_lock:
                if self._container is None:
                    database = await self.database
                    self._container = await database.create_container_if_not_exists(
                        id=self.collection_name,
                        partition_key=PartitionKey(path="/id"),
                    )
        return self._container

    _normalize_key = staticmethod(AzureStorage._normalize_key)

    @override
    def to_storage(self, data: T) -> dict[str, Any]:
        key = self._normalize_key(self.get_key(data))
        if isinstance(data, VersionedBaseModel):
            document = dict(data.to_storage())
        else:
            document = data.model_dump(mode="json", by_alias=True, exclude_none=True)
        document_id = document.get("id")
        if document_id is not None and self._normalize_key(document_id) != key:
            raise ValueError("Document id does not match the model key")
        document["id"] = key
        return document

    @override
    async def create(self, value: T) -> None:
        document = self.to_storage(value)
        if isinstance(document, Coroutine):
            document = await document
        container = await self.container
        try:
            await container.create_item(body=document)
        except CosmosResourceExistsError as exc:
            raise KeyExistsException(
                self.collection_name, self.clazz, document["id"]
            ) from exc

    @override
    async def put(self, key: Any, value: T) -> None:
        """Upsert a value, or create the new key before deleting the old one.

        A key change spans partitions and is not atomic. If the new key already
        exists, neither document is modified.
        """
        old_key = self._normalize_key(key)
        document = self.to_storage(value)
        if isinstance(document, Coroutine):
            document = await document
        new_key = document["id"]
        container = await self.container
        if old_key == new_key:
            await container.upsert_item(body=document)
        else:
            try:
                await container.create_item(body=document)
            except CosmosResourceExistsError as exc:
                raise KeyExistsException(
                    self.collection_name, self.clazz, new_key
                ) from exc
            try:
                await container.delete_item(item=old_key, partition_key=old_key)
            except CosmosResourceNotFoundError:
                pass

    @override
    async def get(self, key: Any) -> T:
        key = self._normalize_key(key)
        container = await self.container
        try:
            document = await container.read_item(item=key, partition_key=key)
        except CosmosResourceNotFoundError as exc:
            raise KeyError(key) from exc
        value = self.from_storage(document)
        if isinstance(value, Coroutine):
            value = await value
        return value

    @override
    async def keys(self) -> AsyncIterator[str]:
        container = await self.container
        async for key in container.query_items(query="SELECT VALUE c.id FROM c"):
            if isinstance(key, dict):
                key = key.get(self.key)
            if key is not None:
                yield key

    @override
    async def delete(self, key: Any) -> None:
        key = self._normalize_key(key)
        container = await self.container
        try:
            await container.delete_item(item=key, partition_key=key)
        except CosmosResourceNotFoundError as exc:
            raise KeyError(key) from exc

    @override
    async def get_all(self, sort: Any = None) -> AsyncIterator[T]:
        if sort is not None:
            raise NotImplementedError("Sorting is not implemented by this adapter")
        container = await self.container
        async for document in container.query_items(query="SELECT VALUE c FROM c"):
            value = self.from_storage(document)
            if isinstance(value, Coroutine):
                value = await value
            yield value

    @override
    async def key_exists(self, needle: Any) -> bool:
        key = self._normalize_key(needle)
        container = await self.container
        try:
            await container.read_item(item=key, partition_key=key)
        except CosmosResourceNotFoundError:
            return False
        return True

    async def count(self) -> int:
        container = await self.container
        rows = container.query_items(query="SELECT VALUE COUNT(1) FROM c")
        return cast(int, await anext(aiter(rows), 0))

    @override
    async def is_empty(self) -> bool:
        container = await self.container
        rows = container.query_items(query="SELECT TOP 1 VALUE c.id FROM c")
        return await anext(aiter(rows), None) is None

    @override
    async def drop(self) -> None:
        keys = [key async for key in self.keys()]
        for key in keys:
            try:
                await self.delete(key)
            except KeyError:
                # Another process may already have deleted this document.
                pass

    @override
    def where(self, field: str, op: OP, value: Any) -> BaseAsyncQuery[T]:
        raise NotImplementedError
