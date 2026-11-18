from datetime import UTC, datetime
from typing import Annotated, ClassVar
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from ampf.base.collection_def import CollectionDef
from ampf.dynamic_cruds.crud_definition import CRUDDefinition
from ampf.dynamic_cruds.dynamic_crud_model import ParentReference
from ampf.dynamic_cruds.dynamic_form_model import FormConfig, FormFieldConfig
from ampf.dynamic_cruds.dynamic_table_model import TableConfig
from ampf.in_memory.in_memory_async_factory import InMemoryAsyncFactory


class ItemHeader(BaseModel):
    __table_config__: ClassVar[TableConfig] = TableConfig(
        title="Items",
        css_class="table-width-sm",
        hidden_columns=("id",),
        record_label="Item",
        record_title_template="{{title}}",
        icon="category",
    )

    id: UUID = Field(default_factory=uuid4)
    title: str = Field(title="Title")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), title="Created at")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), title="Updated at")


class ItemCreate(BaseModel):
    __form_config__: ClassVar[FormConfig] = FormConfig(record_label="Item 2", record_title_template="{{title}}")

    title: str = Field(title="Title")
    content: Annotated[str, Field("", title="Item content"), FormFieldConfig(type="textarea")]


class ItemUpdate(ItemCreate):
    title: str | None = None
    content: str | None = None


class Item(ItemHeader):
    content: str


def test_crud_only_table():
    # Given: A header definition
    # When: Create CRUD definition with header only
    crud_definition = CRUDDefinition("items", Item, ItemHeader, version=1)
    # Then: Only table definition is available
    assert crud_definition.table
    assert not crud_definition.form
    assert crud_definition.key == "items"
    assert crud_definition.version == 1
    # And: A title and an icon are taken from header
    assert crud_definition.title == ItemHeader.__table_config__.title
    assert crud_definition.icon == ItemHeader.__table_config__.icon


def test_crud_table_and_record():
    # Given: A header & record definition
    # When: Create CRUD definition with both classes
    crud_definition = CRUDDefinition("items", Item, ItemHeader, ItemCreate, ItemUpdate)
    # Then: Both definitions are available
    assert crud_definition.table
    assert crud_definition.form
    assert crud_definition.key == "items"
    # And: A version is taken from record
    assert crud_definition.version == ItemCreate.__form_config__.version
    # And: A title and an icon are taken from header
    assert crud_definition.title == ItemHeader.__table_config__.title
    assert crud_definition.icon == ItemHeader.__table_config__.icon


async def test_get_service():
    # Given: A CRUD definition
    crud_definition = CRUDDefinition("items", Item, ItemHeader, ItemCreate, ItemUpdate)
    # And: A registered collection
    InMemoryAsyncFactory(collection_defs=[CollectionDef("items", Item)])
    # When: Create CRUD definition with both classes
    service = crud_definition.get_service()
    # Then: The service is returned
    assert service
    # And: It is operational
    ic = ItemCreate(title="t1", content="test1")
    ir = await service.create(ic)
    ret = await service.get(ir.id)
    assert ret.title == ic.title


def test_parent_reference_serializes_header():
    header = ItemHeader(title="Parent")
    reference = ParentReference[ItemHeader](
        crud_name="items",
        header=header,
        ids={"item_id": header.id},
    )

    parents = reference.get_parents()

    assert parents == {"items": header.model_dump(mode="json")}
    assert parents["items"]["id"] == str(header.id)
    assert parents["items"]["created_at"] == header.created_at.isoformat().replace("+00:00", "Z")


def test_parent_reference_collects_all_ancestors():
    root_header = ItemHeader(title="Root")
    parent_header = ItemHeader(title="Parent")
    root = ParentReference[ItemHeader](
        crud_name="roots",
        header=root_header,
    )
    reference = ParentReference[ItemHeader](
        crud_name="parents",
        header=parent_header,
        parent_reference=root,
    )

    assert reference.get_parents() == {
        "roots": root_header.model_dump(mode="json"),
        "parents": parent_header.model_dump(mode="json"),
    }
    # Pobranie całej hierarchii nie zmienia referencji przodka.
    assert root.get_parents() == {
        "roots": root_header.model_dump(mode="json"),
    }


def test_parent_reference_defaults():
    reference = ParentReference[ItemHeader](
        crud_name="items",
        header=ItemHeader(title="Parent"),
    )

    assert reference.ids is None
    assert reference.parent_reference is None
