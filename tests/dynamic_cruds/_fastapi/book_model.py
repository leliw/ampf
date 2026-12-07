from datetime import UTC, date, datetime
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


class BookHeader(HeaderModel):
    __table_config__: ClassVar[TableConfig] = TableConfig(
        title="Books",
        icon="menu_book",
        css_class="table-width-lg",
        hidden_columns=("id",),
        record_label="Book",
        record_title_template="{{title}}",
    )

    id: UUID = Field(default_factory=uuid4)
    title: str = Field(title="Book title")
    isbn: str = Field(title="ISBN")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), title="Created at")
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), title="Updated at")


class BookCreate(CreateModel):
    __form_config__: ClassVar[FormConfig] = FormConfig(
        record_label="Book",
        record_title_template="{{title}}",
    )

    title: str = Field(title="Book title")
    isbn: str = Field(title="ISBN")
    description: Annotated[str, Field("", title="Description"), FormFieldConfig(type="textarea")]
    publication_date: date | None = Field(None, title="Publication date")
    page_count: int | None = Field(None, title="Page count", gt=0)
    author_id: Annotated[UUID, Field(title="Author"), FormFieldConfig(type="select", for_each_record_in="authors")]
    category_ids: list[UUID] = Field(default_factory=list, title="Categories")


class BookUpdate(BaseModel):
    title: str | None = None
    isbn: str | None = None
    description: str | None = None
    publication_date: date | None = None
    page_count: int | None = Field(None, gt=0)
    author_id: UUID | None = None
    category_ids: list[UUID] | None = None


class Book(BookHeader):
    description: str = Field("", title="Description")
    publication_date: date | None = Field(None, title="Publication date")
    page_count: int | None = Field(None, title="Page count", gt=0)
    author_id: Annotated[UUID, Field(title="Author"), FormFieldConfig(type="select")]
    category_ids: list[UUID] = Field(default_factory=list, title="Categories")


class BookView(ViewModel):
    title: str = Field(title="Book title")
    isbn: str = Field(title="ISBN")
    description: Annotated[str, Field(title="Description"), FormFieldConfig(type="textarea")]
    publication_date: date | None = Field(title="Publication date")
    page_count: int | None = Field(title="Page count")
    author_id: UUID = Field(title="Author")
    category_ids: list[UUID] = Field(title="Categories")
    created_at: datetime = Field(title="Created at")
    updated_at: datetime = Field(title="Updated at")


BOOKS_DEF = CRUDDefinition("books", Book, BookHeader, BookCreate, BookUpdate, BookView)
