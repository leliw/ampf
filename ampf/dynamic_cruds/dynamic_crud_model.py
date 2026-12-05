from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ampf.dynamic_cruds.dynamic_form_model import FormDefinition, ViewDefinition
from ampf.dynamic_cruds.dynamic_table_model import TableDefinition


class ParentReference[H: BaseModel](BaseModel):
    crud_name: str
    header: H
    ids: dict[str, Any] | None = None
    parent_reference: ParentReference | None = None

    def get_parents(self) -> dict[str, dict[str, Any]]:
        parents = self.parent_reference.get_parents() if self.parent_reference else {}
        parents[self.crud_name] = self.header.model_dump(mode="json")
        return parents


class SelectOption(BaseModel):
    id: str
    label: str


class CRUDDefinitionHeader(BaseModel):
    name: str
    title: str | None = None
    icon: str | None = None


class CRUDDefinitionDTO(CRUDDefinitionHeader):
    table: TableDefinition
    form: FormDefinition | None
    view: ViewDefinition | None
