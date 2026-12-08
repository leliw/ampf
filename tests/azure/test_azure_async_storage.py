import asyncio
from datetime import date
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest
from azure.cosmos.aio import ContainerProxy, DatabaseProxy
from azure.cosmos.exceptions import (
    CosmosHttpResponseError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)
from pydantic import BaseModel, Field

from ampf.azure.azure_async_storage import AzureAsyncStorage
from ampf.base.exceptions import KeyExistsException
from ampf.base.versioned_base_model import StorageFormatFlags, VersionedBaseModel


class Item(BaseModel):
    name: str
    embedding: list[float] | None = None


async def rows(values):
    for value in values:
        yield value


@pytest.fixture
def container():
    return Mock(spec=ContainerProxy)


@pytest.fixture
def database(container):
    database = Mock(spec=DatabaseProxy)
    database.create_container_if_not_exists = AsyncMock(return_value=container)
    return database


@pytest.fixture
def storage(database):
    return AzureAsyncStorage("items", Item, database)


async def test_lazy_resources_are_initialized_once(database, container):
    factory = AsyncMock(return_value=database)
    storage = AzureAsyncStorage("items", Item, factory)
    factory.assert_not_called()
    database.create_container_if_not_exists.assert_not_called()
    results = await asyncio.gather(*(storage.container for _ in range(10)))
    assert all(result is container for result in results)
    factory.assert_awaited_once()
    database.create_container_if_not_exists.assert_awaited_once()
    kwargs = database.create_container_if_not_exists.call_args.kwargs
    assert kwargs["id"] == "items"
    assert kwargs["partition_key"]["paths"] == ["/id"]
    assert await storage.database is database


async def test_sync_database_factory(database):
    factory = Mock(return_value=database)
    storage = AzureAsyncStorage("items", Item, factory)
    assert await storage.database is database
    assert await storage.database is database
    factory.assert_called_once_with()


async def test_initialization_can_be_retried(database, container):
    database.create_container_if_not_exists.side_effect = [RuntimeError(), container]
    storage = AzureAsyncStorage("items", Item, database)
    with pytest.raises(RuntimeError):
        await storage.container
    assert await storage.container is container


async def test_create_get(storage, container):
    item = Item(name="test")
    await storage.create(item)
    container.create_item.assert_awaited_once_with(body={"name": "test", "id": "test"})
    container.read_item.return_value = {"name": "test", "id": "test"}
    assert await storage.get("test") == item
    container.read_item.assert_awaited_once_with(item="test", partition_key="test")


async def test_duplicate_create(storage, container):
    container.create_item.side_effect = CosmosResourceExistsError()
    with pytest.raises(KeyExistsException):
        await storage.create(Item(name="test"))
    container.read_item.assert_not_called()


async def test_put_and_save(storage, container):
    await storage.put("test", Item(name="test"))
    await storage.save(Item(name="other"))
    assert container.upsert_item.await_count == 2
    container.upsert_item.assert_awaited_with(body={"name": "other", "id": "other"})
    container.create_item.assert_not_called()


async def test_changed_key(storage, container):
    await storage.put("old", Item(name="new"))
    container.create_item.assert_awaited_once_with(body={"name": "new", "id": "new"})
    container.delete_item.assert_awaited_once_with(item="old", partition_key="old")
    assert [call[0] for call in container.mock_calls] == ["create_item", "delete_item"]


async def test_changed_key_conflict_preserves_old(storage, container):
    container.create_item.side_effect = CosmosResourceExistsError()
    with pytest.raises(KeyExistsException):
        await storage.put("old", Item(name="new"))
    container.delete_item.assert_not_called()


async def test_changed_key_missing_old(storage, container):
    container.delete_item.side_effect = CosmosResourceNotFoundError()
    await storage.put("old", Item(name="new"))
    container.create_item.assert_awaited_once()


@pytest.mark.parametrize("method", ["get", "delete"])
async def test_missing_key(storage, container, method):
    container.read_item.side_effect = CosmosResourceNotFoundError()
    container.delete_item.side_effect = CosmosResourceNotFoundError()
    with pytest.raises(KeyError) as exc:
        await getattr(storage, method)("missing")
    assert exc.value.args == ("missing",)


async def test_key_exists(storage, container):
    assert await storage.key_exists("test")
    container.read_item.side_effect = CosmosResourceNotFoundError()
    assert not await storage.key_exists("missing")
    container.read_item.side_effect = CosmosHttpResponseError(status_code=403)
    with pytest.raises(CosmosHttpResponseError):
        await storage.key_exists("test")


async def test_keys_and_get_all(storage, container):
    container.query_items.return_value = rows(["one", "two"])
    assert [key async for key in storage.keys()] == ["one", "two"]  # noqa: SIM118 (async storage, not a dict)
    container.query_items.return_value = rows(
        [{"id": "one", "name": "one"}, {"id": "two", "name": "two"}]
    )
    assert [item async for item in storage.get_all()] == [
        Item(name="one"),
        Item(name="two"),
    ]
    container.read_item.assert_not_called()


async def test_count_and_is_empty(storage, container):
    container.query_items.return_value = rows([2])
    assert await storage.count() == 2
    container.query_items.return_value = rows([])
    assert await storage.count() == 0
    container.query_items.return_value = rows([])
    assert await storage.is_empty()
    container.query_items.return_value = rows(["one"])
    assert not await storage.is_empty()


async def test_drop_tolerates_concurrent_deletion(storage, container):
    container.query_items.return_value = rows(["one", "two"])
    container.delete_item.side_effect = [CosmosResourceNotFoundError(), None]
    await storage.drop()
    assert container.delete_item.await_count == 2


async def test_patch(storage, container):
    container.read_item.return_value = {"name": "test", "id": "test"}
    result = await storage.patch("test", {"embedding": [1.0]})
    assert result == Item(name="test", embedding=[1.0])
    container.upsert_item.assert_awaited_once_with(
        body={"name": "test", "embedding": [1.0], "id": "test"}
    )


@pytest.mark.parametrize(
    "key", [None, "", "a/b", "a\\b", "a?b", "a#b", "x" * 1024, "ą" * 512]
)
async def test_invalid_keys(storage, database, key):
    with pytest.raises(ValueError):
        await storage.get(key)
    database.create_container_if_not_exists.assert_not_called()


def test_json_serialization(database):
    class JsonItem(BaseModel):
        uuid: UUID
        created: date = Field(serialization_alias="createdAt")

    item = JsonItem(uuid=UUID(int=1), created=date(2025, 1, 2))
    storage = AzureAsyncStorage("items", JsonItem, database)
    assert storage.to_storage(item) == {
        "uuid": str(item.uuid),
        "createdAt": "2025-01-02",
        "id": str(item.uuid),
    }


def test_id_conflict(database):
    class ConflictingItem(BaseModel):
        name: str
        id: str

    storage = AzureAsyncStorage("items", ConflictingItem, database, key="name")
    with pytest.raises(ValueError):
        storage.to_storage(ConflictingItem(name="one", id="two"))


def test_invalid_constructor(database):
    with pytest.raises(TypeError):
        AzureAsyncStorage("items", Item, database, key=lambda item: item.name)
    with pytest.raises(TypeError):
        AzureAsyncStorage("items", Item, object())


async def test_unsupported_queries(storage):
    with pytest.raises(NotImplementedError):
        storage.where("name", "==", "test")
    with pytest.raises(NotImplementedError):
        _ = [item async for item in storage.get_all(sort="name")]


class VersionedItem(VersionedBaseModel):
    CURRENT_VERSION = 2
    FORMAT_FLAGS = StorageFormatFlags(migrate_legacy_on_read=True)
    name: str

    @classmethod
    def from_storage(cls, data):
        return cls.model_validate(data)

    def to_storage(self):
        return self.model_dump(exclude_none=True)


@pytest.mark.parametrize("method", ["get", "get_all"])
async def test_versioned_migration(database, container, method):
    storage = AzureAsyncStorage("items", VersionedItem, database, key="name")
    legacy = {"name": "test", "id": "test", "v": 1}
    container.read_item.return_value = legacy
    container.query_items.return_value = rows([legacy])
    if method == "get":
        result = await storage.get("test")
    else:
        result = await anext(storage.get_all())
    assert result.v == 2
    container.upsert_item.assert_awaited_once_with(
        body={"name": "test", "id": "test", "v": 2}
    )
