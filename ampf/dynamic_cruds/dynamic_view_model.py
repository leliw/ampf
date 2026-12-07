from dataclasses import dataclass
from typing import Self

from pydantic import BaseModel

from .dynamic_form_model import FieldDefinition
from .dynamic_table_model import ActionDefinition


@dataclass(frozen=True)
class ViewConfig:
    version: int = 1
    record_label: str | None = None
    record_title_template: str | None = None
    css_class: str | None = None
    actions: list[ActionDefinition] | None = None


class ViewDefinition(BaseModel):
    version: int = 1
    record_label: str
    record_title_template: str | None = None
    css_class: str | None = None
    fields: list[FieldDefinition]
    actions: list[ActionDefinition] | None = None

    @classmethod
    def from_pydantic_model(
        cls,
        model: type[BaseModel],
        version: int | None = None,
        title: str | None = None,
        css_class: str | None = None,
    ) -> Self:
        config = getattr(model, "__view_config__", ViewConfig())
        fields = [FieldDefinition.from_field_info(key, field_info) for key, field_info in model.model_fields.items()]
        return cls(
            version=(version if version is not None else config.version),
            record_label=(title if title is not None else config.record_label or model.__name__),
            record_title_template=config.record_title_template,
            css_class=(css_class if css_class is not None else config.css_class),
            fields=fields,
            actions=config.actions,
        )
