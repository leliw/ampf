import logging
from collections.abc import AsyncGenerator
from uuid import UUID

from pydantic import BaseModel, TypeAdapter
from pystache import Renderer

from ampf.base import BaseAsyncCollectionStorage
from ampf.cruds import CRUDService
from ampf.dynamic_cruds.dynamic_crud_model import ParentReference, SelectOption
from ampf.dynamic_cruds.dynamic_form_model import FormDefinition, ViewDefinition
from ampf.dynamic_cruds.dynamic_table_model import TableDefinition

_log = logging.getLogger(__name__)


class DynamicCRUDService[R: BaseModel, H: BaseModel, C: BaseModel, U: BaseModel, V: BaseModel](CRUDService[R, H, C, U]):
    def __init__(
        self,
        storage: BaseAsyncCollectionStorage[R],
        record_class: type[R] | TypeAdapter[R],
        header_class: type[H],
        create_class: type[C] | None = None,
        update_class: type[U] | None = None,
        view_class: type[V] | None = None,
        parent_reference: ParentReference[BaseModel] | None = None,
    ) -> None:
        super().__init__(
            storage,
            record_class,
            header_class,
            create_class,
            update_class,
            parent_reference.ids if parent_reference else None,
        )
        self.view_class = view_class
        self.table_definition: TableDefinition | None = None
        self.form_definition: FormDefinition | None = None
        self.view_definition: ViewDefinition | None = None
        self.parent_reference = parent_reference

    def get_table_definition(self) -> TableDefinition:
        if not self.table_definition:
            self.table_definition = TableDefinition.from_pydantic_model(
                parents=self.parent_reference.get_parents() if self.parent_reference else None,
                model=self.header_class,
            )
        return self.table_definition

    def get_form_definition(self) -> FormDefinition:
        if not self.form_definition:
            if self.create_class:
                self.form_definition = FormDefinition.from_pydantic_model(self.create_class)
            else:
                raise ValueError("Cannot build form definition without create_class")
        return self.form_definition

    def get_view_definition(self) -> ViewDefinition:
        if not self.view_definition:
            if self.view_class:
                self.view_definition = FormDefinition.from_pydantic_model(self.view_class)
            else:
                raise ValueError("Cannot build view definition without view_class")
        return self.view_definition

    async def record_to_view(self, value: R) -> V:
        value_dict = value.model_dump()
        if not self.view_class:
            raise ValueError("View_class is not set for this DynamicCRUDService")
        return self.view_class.model_validate(value_dict, extra="ignore")

    async def get_view(self, record_id: UUID) -> V:
        record = await self.get(record_id)
        if self.view_class and self.view_class != self.record_class:
            return await self.record_to_view(record)
        return record  # type: ignore

    async def get_options(self) -> AsyncGenerator[SelectOption]:
        table_config = getattr(self.header_class, "__table_config__", None)
        template = getattr(table_config, "record_title_template", None) or "{{id}}"
        renderer = Renderer(escape=lambda text: text)
        async for header in self.get_headers():
            label = renderer.render(template, header.model_dump(mode="json"))
            id = str(header.id)  # pyright: ignore[reportAttributeAccessIssue]
            yield SelectOption(id=id, label=label)
