from datetime import date, datetime
from types import UnionType
from typing import Annotated, Literal, Self, Union, get_args, get_origin

from pydantic import AnyUrl, BaseModel, Field
from pydantic.fields import FieldInfo
from pydantic_core import Url

ColumnType = Literal["text", "textarea", "number", "date", "select", "radio", "checkbox", "url"]


class ColumnDefinition(BaseModel):
    key: str
    label: str
    type: ColumnType = "text"
    sortable: bool = True

    @classmethod
    def from_field_info(cls, key: str, field_info: FieldInfo) -> Self:
        annotation = field_info.annotation
        while True:
            origin = get_origin(annotation)
            if origin is Annotated:
                annotation = get_args(annotation)[0]
                continue
            if origin in (Union, UnionType):
                types = [arg for arg in get_args(annotation) if arg is not type(None)]
                if len(types) == 1:
                    annotation = types[0]
                    continue
            break

        column_type: ColumnType = "text"

        if isinstance(annotation, type):
            if issubclass(annotation, (AnyUrl, Url)):
                column_type = "url"
            elif issubclass(annotation, bool):
                column_type = "checkbox"
            elif issubclass(annotation, (datetime, date)):
                column_type = "date"
            elif issubclass(annotation, (int, float)):
                column_type = "number"

        return cls(key=key, label=field_info.title or key, type=column_type)


class TableDefinition(BaseModel):
    version: int | None = None
    title: str | None = None
    icon: str | None = None
    actions: list[str] = Field(default_factory=lambda: ["add", "edit", "delete"])
    columns: list[ColumnDefinition]
