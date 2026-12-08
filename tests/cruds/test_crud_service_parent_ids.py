from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import BaseModel, Field

from ampf.base.collection_def import CollectionDef
from ampf.base.exceptions import KeyNotExistsException
from ampf.cruds.crud_service import CRUDService
from ampf.in_memory.in_memory_async_factory import InMemoryAsyncFactory

pytestmark = pytest.mark.asyncio


class RecordHeader(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str


class RecordCreate(BaseModel):
    name: str


class RecordUpdate(BaseModel):
    name: str | None = None


class Record(RecordHeader):
    parent_id: UUID
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


@pytest.fixture
def storage():
    factory = InMemoryAsyncFactory()
    return factory.create_collection(CollectionDef("records", Record))


@pytest.fixture
def parent_id() -> UUID:
    return uuid4()


@pytest.fixture
def service(storage, parent_id):
    return CRUDService(
        storage,
        Record,
        RecordHeader,
        RecordCreate,
        RecordUpdate,
        parent_ids={"parent_id": parent_id},
    )


async def test_create_injects_parent_id(service, storage, parent_id):
    created = await service.create(RecordCreate(name="SAP"))

    assert created.parent_id == parent_id
    assert (await storage.get(created.id)).model_dump() == created.model_dump()


async def test_create_accepts_record_with_matching_parent(service, parent_id):
    record = Record(name="SAP", parent_id=parent_id)

    created = await service.create(record)

    assert created.id == record.id
    assert created.parent_id == parent_id


async def test_create_rejects_record_with_other_parent(service, storage):
    record = Record(name="SAP", parent_id=uuid4())

    with pytest.raises(ValueError, match="Parent IDs do not match"):
        await service.create(record)

    with pytest.raises(KeyNotExistsException):
        await storage.get(record.id)


async def test_get_returns_record_with_matching_parent(service, storage, parent_id):
    record = Record(name="SAP", parent_id=parent_id)
    await storage.create(record)

    result = await service.get(record.id)

    assert result.model_dump() == record.model_dump()


async def test_get_rejects_record_with_other_parent(service, storage):
    record = Record(name="SAP", parent_id=uuid4())
    await storage.create(record)

    with pytest.raises(KeyNotExistsException):
        await service.get(record.id)


async def test_get_rejects_missing_record(service):
    with pytest.raises(KeyNotExistsException):
        await service.get(uuid4())


@pytest.mark.parametrize("use_ids", [False, True])
async def test_get_headers_filters_by_parent(service, storage, parent_id, use_ids):
    own = Record(name="SAP", parent_id=parent_id)
    foreign = Record(name="Power BI", parent_id=uuid4())
    await storage.create(own)
    await storage.create(foreign)

    ids = [foreign.id, uuid4(), own.id] if use_ids else None
    headers = [header async for header in service.get_headers(ids)]

    assert [header.id for header in headers] == [own.id]
    assert headers[0].name == "SAP"


@pytest.mark.parametrize("as_model", [False, True])
async def test_update_changes_own_record(service, storage, parent_id, as_model):
    record = Record(
        name="SAP",
        parent_id=parent_id,
        updated_at=datetime(2000, 1, 1, tzinfo=UTC),
    )
    await storage.create(record)
    patch = RecordUpdate(name="ERP") if as_model else {"name": "ERP"}

    updated = await service.update(record.id, patch)

    assert updated.name == "ERP"
    assert updated.parent_id == parent_id
    assert updated.updated_at > record.updated_at
    assert (await storage.get(record.id)).name == "ERP"


async def test_update_rejects_empty_patch(service, parent_id):
    record = await service.create(RecordCreate(name="SAP"))

    with pytest.raises(ValueError, match="Update patch cannot be empty"):
        await service.update(record.id, {})

    assert (await service.get(record.id)).name == "SAP"


@pytest.mark.parametrize("operation", ["update", "delete"])
async def test_mutation_rejects_record_with_other_parent(service, storage, operation):
    record = Record(name="SAP", parent_id=uuid4())
    await storage.create(record)
    before = (await storage.get(record.id)).model_dump()

    with pytest.raises(KeyNotExistsException):
        if operation == "update":
            await service.update(record.id, {"name": "ERP"})
        else:
            await service.delete(record.id)

    assert (await storage.get(record.id)).model_dump() == before


async def test_delete_removes_own_record(service, storage, parent_id):
    record = Record(name="SAP", parent_id=parent_id)
    await storage.create(record)

    await service.delete(record.id)

    with pytest.raises(KeyNotExistsException):
        await storage.get(record.id)


async def test_without_parent_ids_does_not_filter(storage):
    service = CRUDService(storage, Record, RecordHeader, RecordCreate, RecordUpdate)
    records = [
        Record(name="SAP", parent_id=uuid4()),
        Record(name="Power BI", parent_id=uuid4()),
    ]
    for record in records:
        await storage.create(record)

    headers = [header async for header in service.get_headers()]

    assert {header.id for header in headers} == {record.id for record in records}
