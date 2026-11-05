from uuid import UUID, uuid4

import pytest
from pydantic import BaseModel, Field

from ampf.azure.azure_config import AzureConfig
from ampf.azure.azure_factory import AzureFactory
from ampf.base.base_storage import BaseStorage


class TC(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    embedding: list[float] | None = None


@pytest.fixture()
def factory(config: AzureConfig):
    return AzureFactory(config)


def test_create_storage(factory: AzureFactory, collection_name: str):
    # Given: An Azure factory
    # When: Create storage
    storage = factory.create_storage(collection_name, TC)
    # Then: It is returned
    assert isinstance(storage, BaseStorage)
    # And: It can be used
    item = TC(name="test")
    storage.create(item)
    assert storage.get(item.id) == item
    storage.delete(item.id)


def test_create_compact_storage(factory: AzureFactory, collection_name: str):
    storage = factory.create_compact_storage(collection_name, TC)
    assert storage is not None
