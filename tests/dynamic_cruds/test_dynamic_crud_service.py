from datetime import UTC, datetime
from typing import Annotated, ClassVar
from uuid import UUID, uuid4

import pytest
from pydantic import BaseModel, Field

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.base.collection_def import CollectionDef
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

