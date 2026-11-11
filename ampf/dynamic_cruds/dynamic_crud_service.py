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
        self.table_definition = TableDefinition.from_pydantic_model(header_class)
        self.form_definition = FormDefinition.from_pydantic_model(create_class) if create_class else None

    def get_table_definition(self) -> TableDefinition:
        return self.table_definition

    def get_form_definition(self) -> FormDefinition:
        if not self.form_definition:
            raise ValueError
        return self.form_definition

    async def get_options(self) -> AsyncGenerator[SelectOption]:
        table_config = getattr(self.header_class, "__table_config__", None)
        template = getattr(table_config, "record_title_template", None) or "{{id}}"
        renderer = Renderer(escape=lambda text: text)
        async for header in self.get_headers():
            label = renderer.render(template, header.model_dump(mode="json"))
            id = str(header.id)  # pyright: ignore[reportAttributeAccessIssue]
            yield SelectOption(id=id, label=label)
