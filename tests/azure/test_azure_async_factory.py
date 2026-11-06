from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from pydantic import BaseModel, Field

from ampf.azure.azure_async_factory import AzureAsyncFactory
from ampf.azure.azure_config import AzureConfig
from ampf.base.base_async_storage import BaseAsyncStorage


class TC(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    embedding: list[float] | None = None


@pytest_asyncio.fixture()
async def factory(config: AzureConfig) -> AsyncIterator[AzureAsyncFactory]:
    factory = AzureAsyncFactory(config)
    try:
        yield factory
    finally:
        await factory.aclose()


@pytest.mark.asyncio
async def test_create_storage(
    factory: AzureAsyncFactory,
    collection_name: str,
):
    # Given: An Azure async factory
    # When: Create storage
    storage = factory.create_storage(collection_name, TC)

    # Then: It is returned
    assert isinstance(storage, BaseAsyncStorage)

    # And: It can be used
    item = TC(name="test")
    await storage.create(item)
    try:
        assert await storage.get(item.id) == item
    finally:
        await storage.delete(item.id)


@pytest.mark.asyncio
async def test_create_compact_storage(
    factory: AzureAsyncFactory,
    collection_name: str,
):
    storage = factory.create_compact_storage(collection_name, TC)
    assert storage is not None


@pytest.mark.asyncio
async def test_create_storage_is_lazy(
    factory: AzureAsyncFactory,
    collection_name: str,
):
    # Creating storage should not initialize the Cosmos client.
    storage = factory.create_storage(collection_name, TC)

    assert isinstance(storage, BaseAsyncStorage)
    assert factory._client is None
    assert factory._database is None


@pytest.mark.asyncio
async def test_storages_share_database(
    factory: AzureAsyncFactory,
    collection_name: str,
):
    first = factory.create_storage(collection_name, TC)
    second = factory.create_storage(collection_name, TC)

    assert await first.database is await second.database


@pytest.mark.asyncio
async def test_create_blob_storage_is_not_implemented(
    factory: AzureAsyncFactory,
):
    with pytest.raises(NotImplementedError):
        factory.create_blob_storage()
