from ampf.base import BaseAsyncCollectionStorage
from ampf.cruds import CRUDService
from pydantic import BaseModel, TypeAdapter

from .dynamic_form_model import FormDefinition
from .dynamic_table_model import TableDefinition


class DynamicCRUDService[R: BaseModel, H: BaseModel, C: BaseModel, U: BaseModel](CRUDService[R, H, C, U]):
    def __init__(
        self,
        storage: BaseAsyncCollectionStorage[R],
        record_class: type[R] | TypeAdapter[R],
        header_class: type[H],
        create_class: type[C] | None = None,
        update_class: type[U] | None = None,
    ) -> None:
        super().__init__(
            storage,
            record_class,
            header_class,
            create_class,
            update_class,
        )
        self.table_definition = TableDefinition.from_pydantic_model(header_class)
        self.form_definition = FormDefinition.from_pydantic_model(create_class) if create_class else None

    def get_table_definition(self) -> TableDefinition:
        return self.table_definition

    def get_form_definition(self) -> FormDefinition:
        if not self.form_definition:
            raise ValueError
        return self.form_definition
