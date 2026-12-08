import pytest
from azure.cosmos import CosmosClient
from pydantic import BaseModel

from ampf.azure.azure_config import AzureConfig
from ampf.azure.azure_storage import AzureStorage
from ampf.base.exceptions import KeyExistsException


class TC(BaseModel):
    name: str
    embedding: list[float] | None = None


@pytest.fixture()
def storage(config: AzureConfig, collection_name: str):
    client = CosmosClient(url=config.cosmos_endpoint, credential=config.cosmos_key)
    database = client.get_database_client(config.cosmos_database)
    storage = AzureStorage(collection_name=collection_name, clazz=TC, database=database)
    yield storage
    storage.drop()


def test_create_get(storage: AzureStorage[TC]):
    # Given: A new item
    item = TC(name="test")
    # When: It is created in storage
    storage.create(item)
    # And: It is read
    item2 = storage.get("test")
    # Then: It is the same value
    assert item2 == item


def test_create_twice(storage: AzureStorage[TC]):
    # Given: A new item
    item = TC(name="test")
    # When: It is created in storage twice
    storage.create(item)
    # Then: An exception is raised
    with pytest.raises(KeyExistsException):
        storage.create(item)


def test_get_all(storage: AzureStorage[TC]):
    # Given: Two stored items
    item1 = TC(name="test1")
    item2 = TC(name="test2")
    storage.create(item1)
    storage.create(item2)
    # When: Get all
    items = list(storage.get_all())
    # Then: They both are returned
    assert item1 in items
    assert item2 in items
    assert len(items) == 2


def test_key_exists(storage: AzureStorage[TC]):
    # Given: Two items where one exists
    item1 = TC(name="test1")
    item2 = TC(name="test2")
    storage.create(item1)
    # When: Check existence
    e1 = storage.key_exists(item1.name)
    e2 = storage.key_exists(item2.name)
    # Then:
    assert e1
    assert not e2


def test_count(storage: AzureStorage[TC]):
    # Given: Two stored items
    item1 = TC(name="test1")
    item2 = TC(name="test2")
    storage.create(item1)
    storage.create(item2)
    # When: Count these items
    items = storage.count()
    # Then: They both are returned
    assert items == 2


def test_is_empty(storage: AzureStorage[TC]):
    assert storage.is_empty()

    storage.create(TC(name="test1"))
    assert not storage.is_empty()


def test_put_with_changed_key(storage: AzureStorage[TC]):
    # Given: A stored item
    item1 = TC(name="test1")
    storage.create(item1)
    # When: Put an item with different key
    item2 = TC(name="test2")
    storage.put("test1", item2)
    # Then: An old key not exists
    assert not storage.key_exists("test1")
    # And: New item can be read
    item = storage.get("test2")
    assert item == item2


def test_storage(storage: AzureStorage[TC]):
    storage.put("test", TC(name="test"))

    assert storage.get("test") == TC(name="test")
    assert list(storage.keys()) == ["test"]
    assert list(storage.get_all()) == [TC(name="test")]

    storage.delete("test")

    assert list(storage.keys()) == []

    storage.put("test2", TC(name="test2"))
    storage.put("test3", TC(name="test3"))
    storage.drop()

    assert list(storage.keys()) == []
