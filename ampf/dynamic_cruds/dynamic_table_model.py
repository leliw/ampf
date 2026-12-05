from dataclasses import dataclass
from datetime import date, datetime
from types import UnionType
from typing import Annotated, Any, Self, Union, get_args, get_origin

from pydantic import AnyUrl, BaseModel, Field
from pydantic.fields import FieldInfo
from pydantic_core import Url

from ampf.dynamic_cruds.field_types import ColumnType

from .dynamic_form_model import FieldDefinition, FormDefinition


class ActionDefinition(BaseModel):
    name: str
    icon: str | None = None
    tooltip: str | None = None
    routerLink: list[str] | None = None

    @classmethod
    def ADD(cls, tooltip: str | None = None) -> Self:
        return cls(name="add", icon="add", routerLink=["new"], tooltip=tooltip or "Add")

    @classmethod
    def EDIT(cls, tooltip: str | None = None) -> Self:
        return cls(name="edit", icon="edit", routerLink=["edit"], tooltip=tooltip or "Edit")

    @classmethod
    def VIEW(cls, tooltip: str | None = None) -> Self:
        return cls(name="view", icon="preview", routerLink=["view"], tooltip=tooltip or "View")

    @classmethod
    def DELETE(cls, tooltip: str | None = None) -> Self:
        return cls(name="delete", icon="delete", tooltip=tooltip or "Delete")


@dataclass(frozen=True)
class TableConfig:
    version: int | None = None
    title: str | None = None
    css_class: str | None = None
    icon: str | None = None
    actions: list[str] | None = None
    record_label: str | None = None
    record_title_template: str | None = None
    hidden_columns: tuple[str, ...] = ()
    table_actions: list[ActionDefinition] | None = None
    record_actions: list[ActionDefinition] | None = None


class ColumnDefinition(BaseModel):
    key: str
    label: str
    type: ColumnType = "text"
    sortable: bool = True

    @classmethod
    def from_form_field(cls, form_field: FieldDefinition) -> Self:
        if form_field.type == "markdown":
            raise ValueError("Markdown fields cannot be used as table columns.")
        if form_field.type == "group":
            raise ValueError("Group fields cannot be used as table columns.")
        if form_field.type == "list":
            raise ValueError("List fields cannot be used as table columns.")
        return cls(key=form_field.key, label=form_field.label, type=form_field.type)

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
    css_class: str | None = None
    icon: str | None = None
    actions: list[str] = Field(default_factory=lambda: ["add", "edit", "delete"])
    record_label: str | None = None
    record_title_template: str | None = None
    columns: list[ColumnDefinition]
    parents: dict[str, dict[str, Any]] | None = None
    table_actions: list[ActionDefinition] | None = None
    record_actions: list[ActionDefinition] | None = None

    @classmethod
    def from_form_definition(
        cls,
        form: FormDefinition,
        version: int | None = None,
        title: str | None = None,
        icon: str | None = None,
        actions: list[str] | None = None,
    ) -> Self:
        columns = [ColumnDefinition.from_form_field(f) for f in form.fields if f.type != "group"]
        return cls(
            version=version if version is not None else form.version,
            title=title if title is not None else form.record_label,
            icon=icon,
            actions=actions if actions is not None else ["add", "edit", "delete"],
            columns=columns,
        )

    @classmethod
    def from_pydantic_model(
        cls,
        model: type[BaseModel],
        version: int | None = None,
        title: str | None = None,
        icon: str | None = None,
        actions: list[str] | None = None,
        parents: dict[str, dict[str, Any]] | None = None,
    ) -> Self:
        config: TableConfig = getattr(model, "__table_config__", TableConfig())
        fields = [
            ColumnDefinition.from_field_info(k, v)
            for k, v in model.model_fields.items()
            if k not in config.hidden_columns
        ]
        if actions is None:
            actions = config.actions if config.actions is not None else ["add", "edit", "delete"]
        return cls(
            version=version if version is not None else config.version,
            title=title if title is not None else config.title or model.__name__,
            css_class=config.css_class,
            icon=icon if icon is not None else config.icon,
            actions=actions or [],
            record_label=config.record_label or model.__name__,
            record_title_template=config.record_title_template,
            columns=fields,
            parents=parents,
            table_actions=config.table_actions,
            record_actions=config.record_actions,
        )
