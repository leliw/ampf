from pydantic import BaseModel

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.dependency.dependency_registry import DependencyRegistry

from .dynamic_crud_service import DynamicCRUDService
from .dynamic_form_model import FormDefinition
from .dynamic_table_model import TableDefinition


class CRUDDefinition[R: BaseModel, H: BaseModel, C: BaseModel, U: BaseModel, V: BaseModel]:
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
    ) -> None:
        self.key = key
        self.record_class = record_class
        self.header_class = header_class
        self.create_class = create_class
        self.update_class = update_class
        self.view_class = view_class
        self.table = TableDefinition.from_pydantic_model(header_class, version=version, title=title)
        title = title or self.table.title
        if create_class:
            self.form = FormDefinition.from_pydantic_model(create_class, version=version, title=title)
            self.version = version or self.form.version
        else:
            self.form = None
            if not version:
                raise ValueError("Version is required when create_class is omitted")
            self.version = version
        if view_class:
            self.view = FormDefinition.from_pydantic_model(view_class, version=version, title=title)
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
