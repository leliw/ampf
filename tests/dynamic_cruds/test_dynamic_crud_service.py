from datetime import UTC, datetime
from typing import Annotated, ClassVar
from uuid import UUID, uuid4

import pytest
from pydantic import BaseModel, Field

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.base.collection_def import CollectionDef
from ampf.cruds.crud_service import CRUDService
from ampf.dynamic_cruds.dynamic_crud_model import ParentReference
from ampf.dynamic_cruds.dynamic_crud_service import DynamicCRUDService
from ampf.dynamic_cruds.dynamic_form_model import FormConfig, FormFieldConfig
from ampf.dynamic_cruds.dynamic_table_model import TableConfig
from ampf.in_memory.in_memory_async_factory import InMemoryAsyncFactory


class SystemHeader(BaseModel):
    __table_config__: ClassVar[TableConfig] = TableConfig(
        title="Systemy IT",
        css_class="table-width-lg",
        hidden_columns=("id",),
        record_label="System IT",
        record_title_template="{{name}}",
        actions=["add", "edit", "delete", "roles"],
    )

    id: UUID = Field(default_factory=uuid4)
    name: str = Field(title="Nazwa systemu")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), title="Utworzony")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), title="Modyfikowany")


class SystemCreate(BaseModel):
    __form_config__: ClassVar[FormConfig] = FormConfig(record_label="System IT", record_title_template="{{name}}")

    name: str = Field(title="Nazwa systemu")
    description: Annotated[str, Field("", title="Opis systemu"), FormFieldConfig(type="textarea")]


class SystemUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class System(SystemHeader):
    description: str = Field("", title="Opis systemu")


class SystemView(BaseModel):
    __form_config__: ClassVar[FormConfig] = FormConfig(record_label="System IT", record_title_template="{{name}}")

    name: str = Field(title="Nazwa systemu")
    description: Annotated[str, Field("", title="Opis systemu"), FormFieldConfig(type="textarea")]
    created_at: datetime = Field(title="Utworzony")
    updated_at: datetime = Field(title="Modyfikowany")


class SystemService(DynamicCRUDService[System, SystemHeader, SystemCreate, SystemUpdate, SystemView]):
    def __init__(self, storage: BaseAsyncCollectionStorage[System]) -> None:
        super().__init__(storage, System, SystemHeader, SystemCreate, SystemUpdate, SystemView)


@pytest.fixture
def service() -> SystemService:
    factory = InMemoryAsyncFactory()
    storage = factory.create_collection(CollectionDef("systems", System))
    return SystemService(storage)


async def test_get_options(service: SystemService):
    # Given: A service with stored records
    await service.create(SystemCreate(name="SAP", description="Main ERP system"))
    await service.create(SystemCreate(name="Power BI", description="Reporting system"))
    # When: Get options
    options = [o async for o in service.get_options()]
    # Then: Two options are returned
    assert len(options) == 2
    # And: Labels are just names
    assert sorted(o.label for o in options) == ["Power BI", "SAP"]


@pytest.mark.parametrize("with_parent", [False, True])
def test_get_table_definition_includes_parent_context(with_parent: bool):
    factory = InMemoryAsyncFactory()
    storage = factory.create_collection(CollectionDef("systems", System))
    reference = (
        ParentReference[SystemHeader](
            crud_name="parents",
            header=SystemHeader(name="Parent system"),
        )
        if with_parent
        else None
    )
    service = DynamicCRUDService(
        storage=storage,
        record_class=System,
        header_class=SystemHeader,
        parent_reference=reference,
    )

    table = service.get_table_definition()

    assert table.parents == (reference.get_parents() if reference is not None else None)
    assert table.title == SystemHeader.__table_config__.title
    assert service.get_table_definition() is table


@pytest.mark.parametrize("with_parent", [False, True])
def test_service_passes_parent_ids_to_base_service(with_parent: bool, monkeypatch: pytest.MonkeyPatch):
    factory = InMemoryAsyncFactory()
    storage = factory.create_collection(CollectionDef("systems", System))
    reference = (
        ParentReference[SystemHeader](
            crud_name="parents", header=SystemHeader(name="Parent system"), ids={"parent_id": uuid4()}
        )
        if with_parent
        else None
    )

    calls = []

    def fake_init(self, *args, **kwargs):
        calls.append((self, args, kwargs))

    monkeypatch.setattr(CRUDService, "__init__", fake_init)

    service = DynamicCRUDService(
        storage=storage,
        record_class=System,
        header_class=SystemHeader,
        create_class=SystemCreate,
        update_class=SystemUpdate,
        view_class=SystemView,
        parent_reference=reference,
    )

    assert len(calls) == 1
    instance, args, kwargs = calls[0]
    assert instance is service
    assert args == (
        storage,
        System,
        SystemHeader,
        SystemCreate,
        SystemUpdate,
        reference.ids if reference is not None else None,
    )
    assert kwargs == {}
    assert service.parent_reference is reference
