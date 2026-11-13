from datetime import UTC, datetime
from typing import Annotated, ClassVar
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from ampf.dynamic_cruds.dynamic_crud_model import CRUDDefinition
from ampf.dynamic_cruds.dynamic_form_model import FormConfig, FormFieldConfig
from ampf.dynamic_cruds.dynamic_table_model import TableConfig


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


def test_crud_only_table():
    # Given: A header definition
    # When: Create CRUD definition with header only
    crud_definition = CRUDDefinition.from_pydantic_model("item", ItemHeader, version=1)
    # Then: Only table definition is available
    assert crud_definition.table
    assert not crud_definition.form
    assert crud_definition.key == "item"
    assert crud_definition.version == 1
    # And: A title and an icon are taken from header
    assert crud_definition.title == ItemHeader.__table_config__.title
    assert crud_definition.icon == ItemHeader.__table_config__.icon


def test_crud_table_and_record():
    # Given: A header & record definition
    # When: Create CRUD definition with both classes
    crud_definition = CRUDDefinition.from_pydantic_model("item", ItemHeader, ItemCreate)
    # Then: Both definitions are available
    assert crud_definition.table
    assert crud_definition.form
    assert crud_definition.key == "item"
    # And: A version is taken from record
    assert crud_definition.version == ItemCreate.__form_config__.version
    # And: A title and an icon are taken from header
    assert crud_definition.title == ItemHeader.__table_config__.title
    assert crud_definition.icon == ItemHeader.__table_config__.icon
