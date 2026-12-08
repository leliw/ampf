from datetime import UTC, datetime
from typing import Annotated, ClassVar
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from ampf.dynamic_cruds import (
    CreateModel,
    CRUDDefinition,
    FormConfig,
    FormFieldConfig,
    HeaderModel,
    TableConfig,
    ViewModel,
)
from ampf.dynamic_cruds.dynamic_view_model import ViewConfig


class AuthorHeader(HeaderModel):
    __table_config__: ClassVar[TableConfig] = TableConfig(
        title="Authors",
        icon="person",
        css_class="table-width-lg",
        hidden_columns=("id",),
        record_label="Author",
        record_title_template="{{first_name}} {{last_name}}",
    )

    id: UUID = Field(default_factory=uuid4)
    first_name: str = Field(title="First name")
    last_name: str = Field(title="Last name")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), title="Created at")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), title="Updated at")


class AuthorCreate(CreateModel):
    __form_config__: ClassVar[FormConfig] = FormConfig(
        record_label="Author",
        record_title_template="{{first_name}} {{last_name}}",
    )

    first_name: str = Field(title="First name")
    last_name: str = Field(title="Last name")
    biography: Annotated[str, Field("", title="Biography"), FormFieldConfig(type="textarea")]


class AuthorUpdate(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    biography: str | None = None


class Author(AuthorHeader):
    biography: str = Field("", title="Biography")


class AuthorView(ViewModel):
    __view_config__: ClassVar[ViewConfig] = ViewConfig(
        record_label="Author",
        record_title_template="{{first_name}} {{last_name}}",
    )

    first_name: str = Field(title="First name")
    last_name: str = Field(title="Last name")
    biography: Annotated[str, Field(title="Biography"), FormFieldConfig(type="textarea")]
    created_at: datetime = Field(title="Created at")
    updated_at: datetime = Field(title="Updated at")


AUTHORS_DEF = CRUDDefinition("authors", Author, AuthorHeader, AuthorCreate, AuthorUpdate, AuthorView)
