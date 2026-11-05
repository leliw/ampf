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
