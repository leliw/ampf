from collections.abc import AsyncGenerator
from typing import Any

from pydantic import BaseModel, TypeAdapter
from pystache import Renderer

from ampf.base import BaseAsyncCollectionStorage
from ampf.cruds import CRUDService
from ampf.dynamic_cruds.dynamic_crud_model import SelectOption
from ampf.dynamic_cruds.dynamic_form_model import FormDefinition
from ampf.dynamic_cruds.dynamic_table_model import TableDefinition


class DynamicCRUDService[R: BaseModel, H: BaseModel, C: BaseModel, U: BaseModel](CRUDService[R, H, C, U]):
    def __init__(
        self,
        storage: BaseAsyncCollectionStorage[R],
        record_class: type[R] | TypeAdapter[R],
        header_class: type[H],
        create_class: type[C] | None = None,
        update_class: type[U] | None = None,
        parent_ids: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            storage,
            record_class,
            header_class,
            create_class,
            update_class,
            parent_ids,
        )
        self.table_definition: TableDefinition | None = None
        self.form_definition: FormDefinition | None = None

    def get_table_definition(self) -> TableDefinition:
        if not self.table_definition:
            self.table_definition = TableDefinition.from_pydantic_model(self.header_class)
        return self.table_definition

    def get_form_definition(self) -> FormDefinition:
        if not self.form_definition:
            if self.create_class:
                self.form_definition = FormDefinition.from_pydantic_model(self.create_class)
            else:
                raise ValueError("Cannot build form definition without create_class")
        return self.form_definition

    async def get_options(self) -> AsyncGenerator[SelectOption]:
        table_config = getattr(self.header_class, "__table_config__", None)
        template = getattr(table_config, "record_title_template", None) or "{{id}}"
        renderer = Renderer(escape=lambda text: text)
        async for header in self.get_headers():
            label = renderer.render(template, header.model_dump(mode="json"))
            id = str(header.id)  # pyright: ignore[reportAttributeAccessIssue]
            yield SelectOption(id=id, label=label)
