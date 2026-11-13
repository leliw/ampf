from typing import Self

from pydantic import BaseModel, Field

from .dynamic_form_model import FormDefinition
from .dynamic_table_model import TableDefinition


class SelectOption(BaseModel):
    id: str
    label: str


class CRUDDefinitionHeader(BaseModel):
    key: str
    version: int = Field(gt=0)
    title: str
    icon: str | None = None


class CRUDDefinition(CRUDDefinitionHeader):
    table: TableDefinition
    form: FormDefinition | None = None

    @classmethod
    def from_form_definition(
        cls,
        key: str,
        form: FormDefinition,
        version: int | None = None,
        title: str | None = None,
        icon: str | None = None,
    ) -> Self:
        table = TableDefinition.from_form_definition(form)
        return cls(
            key=key,
            version=version or form.version,
            title=title or form.record_label,
            icon=icon,
            table=table,
            form=form,
        )

    def to_header(self) -> CRUDDefinitionHeader:
        return CRUDDefinitionHeader.model_validate(self.model_dump())

    @classmethod
    def from_pydantic_model(
        cls,
        key: str,
        header_model: type[BaseModel],
        record_model: type[BaseModel] | None = None,
        version: int | None = None,
        title: str | None = None,
    ) -> Self:
        table = TableDefinition.from_pydantic_model(header_model, version=version, title=title)
        title = title or table.title
        if record_model:
            form = FormDefinition.from_pydantic_model(record_model, version=version, title=title)
            version = version or form.version
        else:
            form = None
            if not version:
                raise ValueError("Version is required when record_model is omitted")
        if not title:
            raise ValueError("Title is required")
        return cls(
            key=key,
            version=version,
            title=title,
            table=table,
            form=form,
            icon=table.icon,
        )
