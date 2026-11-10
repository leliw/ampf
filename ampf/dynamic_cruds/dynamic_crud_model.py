from typing import Self

from pydantic import BaseModel

from .dynamic_form_model import FormDefinition
from .dynamic_table_model import TableDefinition


class SelectOption(BaseModel):
    id: str
    label: str


class CRUDDefinitionHeader(BaseModel):
    key: str
    version: int
    title: str
    icon: str | None = None


class CRUDDefinition(CRUDDefinitionHeader):
    table: TableDefinition
    form: FormDefinition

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
        record_model: type[BaseModel],
        header_model: type[BaseModel] | None = None,
        key: str | None = None,
        version: int | None = None,
        title: str | None = None,
    ) -> Self:
        form = FormDefinition.from_pydantic_model(record_model, version=version, title=title)
        table = TableDefinition.from_pydantic_model(header_model or record_model, version=version, title=title)
        return cls(
            key=key or record_model.__name__,
            version=version or form.version,
            title=title or form.record_label,
            table=table,
            form=form,
        )
