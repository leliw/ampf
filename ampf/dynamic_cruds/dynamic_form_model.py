from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from types import UnionType
from typing import Annotated, Any, Literal, Self, Union, get_args, get_origin

from pydantic import AnyUrl, BaseModel, StringConstraints
from pydantic.fields import FieldInfo
from pydantic_core import Url

FieldType = Literal[
    "text", "textarea", "markdown", "number", "date", "select", "checkbox", "radio", "url", "group", "list"
]

NonEmptyString = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

FieldVisibilityConditionTuple = tuple[str, Literal["=="], Any]


class FieldVisibilityCondition(BaseModel):
    field: str
    equals: Any

    @classmethod
    def from_tuple(cls, tpl: FieldVisibilityConditionTuple) -> Self:
        return cls(field=tpl[0], equals=tpl[2])


@dataclass(frozen=True)
class FormFieldConfig:
    placeholder: str | None = None
    type: FieldType | None = None
    required: bool | None = None
    css_class: str | None = None
    options: tuple[str, ...] | None = None
    visible_if: FieldVisibilityCondition | FieldVisibilityConditionTuple | None = None
    for_each_record_in: str | None = None


@dataclass(frozen=True)
class FormConfig:
    version: int = 1
    record_label: str | None = None
    record_title_template: str | None = None
    css_class: str | None = None


class FieldDefinition(BaseModel):
    key: str
    label: str
    placeholder: str | None = None
    type: FieldType = "text"
    required: bool = False
    css_class: str | None = None
    options: list[str] | None = None
    children: list[FieldDefinition] | None = None
    items: FieldDefinition | None = None
    visible_if: FieldVisibilityCondition | None = None
    for_each_record_in: str | None = None

    @staticmethod
    def _get_form_field_config(
        field_info: FieldInfo,
    ) -> FormFieldConfig | None:
        return next(
            (metadata for metadata in field_info.metadata if isinstance(metadata, FormFieldConfig)),
            None,
        )

    @classmethod
    def from_field_info(cls, key: str, field_info: FieldInfo) -> Self:
        config = cls._get_form_field_config(field_info)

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

        if get_origin(annotation) is dict and get_args(annotation) == (str, bool):
            return cls(
                key=key,
                label=field_info.title or key,
                type="group",
                required=field_info.is_required(),
                for_each_record_in=key,
                children=[
                    cls(key="{{id}}", label="{{name}}", type="checkbox"),
                ],
            )

        field_type: FieldType = "text"
        children: list[FieldDefinition] | None = None
        items: FieldDefinition | None = None
        options: list[str] | None = None

        if get_origin(annotation) is list or annotation is list:
            field_type = "list"
            args = get_args(annotation)
            item_annotation = args[0] if args else type[Any]
            item_field_info = FieldInfo.from_annotation(item_annotation)
            items = cls.from_field_info(key="{{index}}", field_info=item_field_info)
        elif isinstance(annotation, type):
            if issubclass(annotation, BaseModel):
                field_type = "group"
                children = [
                    cls.from_field_info(child_key, child_field_info)
                    for child_key, child_field_info in annotation.model_fields.items()
                ]
            elif issubclass(annotation, (AnyUrl, Url)):
                field_type = "url"
            elif issubclass(annotation, bool):
                field_type = "checkbox"
            elif issubclass(annotation, (datetime, date)):
                field_type = "date"
            elif issubclass(annotation, (int, float)):
                field_type = "number"
            elif issubclass(annotation, StrEnum):
                field_type = "radio"
                options = [member.value for member in annotation]

        if config:
            if isinstance(config.visible_if, tuple):
                visible_if = FieldVisibilityCondition.from_tuple(config.visible_if)
            else:
                visible_if = config.visible_if
        else:
            visible_if = None
        return cls(
            key=key,
            label=field_info.title or key,
            placeholder=config.placeholder if config else None,
            type=config.type if config and config.type is not None else field_type,
            required=config.required if config and config.required is not None else field_info.is_required(),
            css_class=config.css_class if config else None,
            options=list(config.options) if config and config.options is not None else options,
            items=items,
            children=children,
            visible_if=visible_if,
            for_each_record_in=(
                config.for_each_record_in if config and config.for_each_record_in is not None else None
            ),
        )


class FormDefinition(BaseModel):
    version: int = 1
    record_label: str
    record_title_template: str | None = None
    css_class: str | None = None
    fields: list[FieldDefinition]

    @classmethod
    def from_pydantic_model(
        cls,
        model: type[BaseModel],
        version: int | None = None,
        title: str | None = None,
        css_class: str | None = None,
    ) -> Self:
        config = getattr(model, "__form_config__", FormConfig())
        fields = [FieldDefinition.from_field_info(key, field_info) for key, field_info in model.model_fields.items()]
        return cls(
            version=(version if version is not None else config.version),
            record_label=(title if title is not None else config.record_label or model.__name__),
            record_title_template=config.record_title_template,
            css_class=(css_class if css_class is not None else config.css_class),
            fields=fields,
        )

    def update_field(
        self,
        key: str,
        label: str | None = None,
        placeholder: str | None = None,
        type: FieldType | None = None,
        required: bool | None = None,
        css_class: str | None = None,
        options: list[str] | None = None,
        children: list[FieldDefinition] | None = None,
        visible_if: FieldVisibilityCondition | None = None,
        for_each_record_in: str | None = None,
    ) -> None:
        path = key.split(".")
        if any(not part for part in path):
            raise KeyError(f"Invalid field path: {key!r}")

        current_fields = self.fields
        target_field: FieldDefinition | None = None

        for index, part in enumerate(path):
            target_field = next(
                (field for field in current_fields if field.key == part),
                None,
            )
            if target_field is None:
                missing_path = ".".join(path[: index + 1])
                raise KeyError(f"Field definition {key!r} not found: missing field {missing_path!r}")

            if index < len(path) - 1:
                if target_field.children is None:
                    parent_path = ".".join(path[: index + 1])
                    raise KeyError(f"Field definition {key!r} not found: field {parent_path!r} has no children")
                current_fields = target_field.children

        assert target_field is not None

        if label is not None:
            target_field.label = label
        if placeholder is not None:
            target_field.placeholder = placeholder
        if type is not None:
            target_field.type = type
        if required is not None:
            target_field.required = required
        if css_class is not None:
            target_field.css_class = css_class
        if options is not None:
            target_field.options = options
        if children is not None:
            target_field.children = children
        if visible_if is not None:
            target_field.visible_if = visible_if
        if for_each_record_in is not None:
            target_field.for_each_record_in = for_each_record_in


ViewDefinition = FormDefinition
