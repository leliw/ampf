# Dynamic CRUD - How To

## Simplest use

### 1. Model

There are 5 classes:

- record - is stored in storage / database
- header - is returned as list of records
- create - is used to create (post) record
- update - is used to update (patch) record
- view - is used to present record to user

```python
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
    __view_config__: ClassVar[FormConfig] = FormConfig(
        record_label="Author",
        record_title_template="{{first_name}} {{last_name}}",
    )

    first_name: str = Field(title="First name")
    last_name: str = Field(title="Last name")
    biography: Annotated[str, Field(title="Biography"), FormFieldConfig(type="textarea")]
    created_at: datetime = Field(title="Created at")
    updated_at: datetime = Field(title="Updated at")


AUTHORS_DEF = CRUDDefinition("authors", Author, AuthorHeader, AuthorCreate, AuthorUpdate, AuthorView)
```

### 2. Definitions

All CRUD-s have to be defined. CRUD definitions should also be used to define storage collections.

#### app/storage_def.py

```python
CRUD_DEF: list[CRUDDefinition] = [AUTHORS_DEF]

STORAGE_DEF: list[CollectionDef] = [
    CollectionDef("users", UserInDB, "username"),
    *[CollectionDef(c.key, c.record_class) for c in CRUD_DEF],
]
```

### 3. Router

Add at the end of router definitions.

#### app/main.py

```python
app.include_router(create_crud_routers(CRUD_DEF), prefix="/api")
```

## Customization

### Router
