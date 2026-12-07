from typing import ClassVar

from pydantic import BaseModel

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.dependency.dependency_registry import DependencyRegistry

from .dynamic_crud_service import DynamicCRUDService
from .dynamic_form_model import FormConfig, FormDefinition
from .dynamic_table_model import ActionDefinition, TableConfig, TableDefinition
from .dynamic_view_model import ViewConfig, ViewDefinition


class HeaderModel(BaseModel):
    __table_config__: ClassVar[TableConfig]

class CreateModel(BaseModel):
    __form_config__: ClassVar[FormConfig]


class ViewModel(BaseModel):
    __view_config__: ClassVar[ViewConfig]


class CRUDDefinition[R: BaseModel, H: HeaderModel, C: CreateModel, U: BaseModel, V: ViewModel]:
    def __init__(
        self,
        key: str,
        record_class: type[R],
        header_class: type[H],
        create_class: type[C] | None = None,
        update_class: type[U] | None = None,
        view_class: type[V] | None = None,
        version: int | None = None,
        title: str | None = None,
        admin_role: str | None = None,
        editor_role: str | None = None,
        viewer_role: str | None = None,
    ) -> None:
        self.key = key
        self.record_class = record_class
        self.header_class = header_class
        self.create_class = create_class
        self.update_class = update_class
        self.view_class = view_class
        self.table = TableDefinition.from_pydantic_model(header_class, version=version, title=title)
        if self.table.record_actions is None:
            self.table.record_actions = []
            if self.view_class:
                self.table.record_actions.append(
                    ActionDefinition(name="view", icon="preview", tooltip="View", routerLink=["view"])
                )
            if self.update_class:
                self.table.record_actions.append(
                    ActionDefinition(name="edit", icon="edit", tooltip="Edit", routerLink=["edit"])
                )
            self.table.record_actions.append(ActionDefinition(name="delete", icon="delete", tooltip="Delete"))

        if self.table.table_actions is None:
            self.table.table_actions = []
            if self.create_class:
                self.table.table_actions.append(
                    ActionDefinition(name="add", icon="add", tooltip="Add", routerLink=["new"])
                )

        title = title or self.table.title
        if create_class:
            self.form = FormDefinition.from_pydantic_model(create_class, version=version)
            self.version = version or self.form.version
        else:
            self.form = None
            if not version:
                raise ValueError("Version is required when create_class is omitted")
            self.version = version
        if view_class:
            self.view = ViewDefinition.from_pydantic_model(view_class, version=version)
        else:
            self.view = None
        if not title:
            raise ValueError("Title is required")
        self.title = title
        self.icon = self.table.icon

    def get_service(self) -> DynamicCRUDService[R, H, C, U, V]:
        storage = DependencyRegistry.get(BaseAsyncCollectionStorage[self.record_class])
        service = DynamicCRUDService(
            storage=storage,
            record_class=self.record_class,
            header_class=self.header_class,
            create_class=self.create_class,
            update_class=self.update_class,
            view_class=self.view_class,
        )
        service.table_definition = self.table
        service.form_definition = self.form
        service.view_definition = self.view
        return service
