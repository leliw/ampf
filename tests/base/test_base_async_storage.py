import pytest
from pydantic import BaseModel

from ampf.base.base_async_storage import BaseAsyncStorage
from ampf.in_memory.in_memory_async_storage import InMemoryAsyncStorage
from ampf.in_memory.in_memory_storage import InMemoryStorage


class D(BaseModel):
    name: str
    value: str


@pytest.fixture
def storage():
    storage = InMemoryStorage("test", D)
    async_storage = InMemoryAsyncStorage(storage)
    yield async_storage
    storage.drop()


async def test_update_with_ok(storage: BaseAsyncStorage[D]):
    # Given: A stored object
    await storage.create(D(name="foo", value="beer"))

    # And: Updating function
    async def update(r: D) -> D:
        return r.model_copy(update={"value": "wine"})

    # When: I patch an existing object
    await storage.update_with("foo", update)
    # Then: Is patched
    assert D(name="foo", value="wine") == await storage.get("foo")


async def test_update_with_sync_ok(storage: BaseAsyncStorage[D]):
    # Given: A stored object
    await storage.create(D(name="foo", value="beer"))

    # And: Updating function (synchronous)
    def update(r: D) -> D:
        return r.model_copy(update={"value": "wine"})

    # When: I patch an existing object
    await storage.update_with("foo", update)
    # Then: Is patched
    assert D(name="foo", value="wine") == await storage.get("foo")

async def test_update_with_error(storage: BaseAsyncStorage[D]):
    # Given: A stored object
    await storage.create(D(name="foo", value="beer1"))

    # And: Updating function with validation
    async def update(r: D) -> D:
        if r.value != "beer":
            raise ValueError
        return r.model_copy(update={"value": "wine"})

    # When: I patch an existing object
    with pytest.raises(ValueError):
        # Then:
        await storage.update_with("foo", update)
