from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

import pytest
from pydantic import AnyUrl, BaseModel, Field, create_model
from pydantic_core import Url

from ampf.dynamic_cruds.dynamic_form_model import (
    FieldDefinition,
    FieldVisibilityCondition,
    FormConfig,
    FormFieldConfig,
    NonEmptyString,
)
from ampf.dynamic_cruds.dynamic_view_model import ViewDefinition


class Status(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class Address(BaseModel):
    city: str = Field(title="City")
    postal_code: str | None = None


class Profile(BaseModel):
    name: str
    address: Address


@pytest.mark.parametrize(
    ("annotation", "expected_type", "expected_options"),
    [
        (str, "text", None),
        (NonEmptyString, "text", None),
        (bool, "checkbox", None),
        (int, "number", None),
        (float, "number", None),
        (date, "date", None),
        (datetime, "date", None),
        (AnyUrl, "url", None),
        (Url, "url", None),
        (Status, "radio", ["active", "inactive"]),
        (str | None, "text", None),
        (bool | None, "checkbox", None),
        (Annotated[int | None, "metadata"], "number", None),
        (int | str, "text", None),
        (list[str], "list", None),
        (Literal["first", "second"], "text", None),
    ],
)
def test_from_field_info_infers_type(
    annotation: Any,
    expected_type: str,
    expected_options: list[str] | None,
) -> None:
    # Given: A required field with the specified annotation.
    model = create_model("Example", value=(annotation, ...))

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info("value", model.model_fields["value"])

    # Then: The field type and options match the annotation.
    assert result.type == expected_type
    assert result.options == expected_options
    assert result.key == "value"
    assert result.label == "value"
    assert result.required is True


@pytest.mark.parametrize(
    ("annotation", "default", "expected_required"),
    [
        (str, ..., True),
        (str, "default", False),
        (str | None, ..., True),
        (str | None, None, False),
        (list[str], Field(default_factory=list), False),
    ],
)
def test_from_field_info_preserves_pydantic_required_semantics(
    annotation: Any,
    default: Any,
    expected_required: bool,
) -> None:
    # Given: A field whose required status depends on its default.
    model = create_model("Example", value=(annotation, default))

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info("value", model.model_fields["value"])

    # Then: Nullable annotations alone do not make a field optional.
    assert result.required is expected_required


@pytest.mark.parametrize(
    ("title", "expected_label"),
    [
        (None, "value"),
        ("Display name", "Display name"),
        ("", "value"),
    ],
)
def test_from_field_info_uses_title_or_key(
    title: str | None,
    expected_label: str,
) -> None:
    # Given: A field with an optional title.
    model = create_model("Example", value=(str, Field(title=title)))

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info("value", model.model_fields["value"])

    # Then: A non-empty title takes precedence over the key.
    assert result.label == expected_label


def test_from_field_info_applies_configuration() -> None:
    # Given: A field with unrelated metadata and explicit configuration.
    config = FormFieldConfig(
        placeholder="Choose a value",
        type="select",
        required=False,
        css_class="wide",
        options=("first", "second"),
        visible_if=("enabled", "==", True),
        for_each_record_in="records",
    )
    model = create_model(
        "Example",
        value=(Annotated[Status, "unrelated metadata", config], ...),
    )

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info("value", model.model_fields["value"])

    # Then: Configuration overrides inferred values.
    assert result.placeholder == "Choose a value"
    assert result.type == "select"
    assert result.required is False
    assert result.css_class == "wide"
    assert result.options == ["first", "second"]
    assert result.visible_if == FieldVisibilityCondition(field="enabled", equals=True)
    assert result.for_each_record_in == "records"


def test_from_field_info_preserves_inference_with_empty_configuration() -> None:
    # Given: An enum field with an empty configuration.
    model = create_model(
        "Example",
        value=(Annotated[Status, FormFieldConfig()], ...),
    )

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info("value", model.model_fields["value"])

    # Then: Unspecified configuration values preserve inference.
    assert result.type == "radio"
    assert result.options == ["active", "inactive"]
    assert result.required is True
    assert result.visible_if is None


def test_from_field_info_accepts_empty_options_and_required_override() -> None:
    # Given: A defaulted enum field with explicit empty options.
    config = FormFieldConfig(options=(), required=True)
    model = create_model(
        "Example",
        value=(Annotated[Status, config], Status.ACTIVE),
    )

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info("value", model.model_fields["value"])

    # Then: Empty options and an explicit required flag are respected.
    assert result.options == []
    assert result.required is True


def test_from_field_info_accepts_visibility_condition_model() -> None:
    # Given: A field configured with a visibility condition model.
    condition = FieldVisibilityCondition(field="status", equals="active")
    model = create_model(
        "Example",
        value=(Annotated[str, FormFieldConfig(visible_if=condition)], ...),
    )

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info("value", model.model_fields["value"])

    # Then: The condition is preserved.
    assert result.visible_if == condition


@pytest.mark.parametrize("equals", [True, False, None, 0, "active", ["a", "b"]])
def test_visibility_condition_from_tuple(equals: Any) -> None:
    # Given: A tuple containing a field name and comparison value.
    condition = ("status", "==", equals)

    # When: The tuple is converted to a condition model.
    result = FieldVisibilityCondition.from_tuple(condition)

    # Then: The field name and comparison value are preserved.
    assert result.field == "status"
    assert result.equals == equals


@pytest.mark.parametrize("annotation", [Address, Address | None])
def test_from_field_info_generates_nested_group(annotation: Any) -> None:
    # Given: A field containing a nested Pydantic model.
    model = create_model("Example", address=(annotation, ...))

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info(
        "address",
        model.model_fields["address"],
    )

    # Then: The nested model becomes a group with ordered children.
    assert result.type == "group"
    assert result.children is not None
    assert [child.key for child in result.children] == ["city", "postal_code"]
    assert result.children[0].label == "City"
    assert result.children[0].required is True
    assert result.children[1].required is False


@pytest.mark.parametrize("annotation", [dict[str, bool], dict[str, bool] | None])
def test_from_field_info_generates_repeated_checkbox_group(annotation: Any) -> None:
    # Given: A string-to-boolean dictionary field.
    model = create_model(
        "Example",
        permissions=(annotation, Field(title="Permissions")),
    )

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info(
        "permissions",
        model.model_fields["permissions"],
    )

    # Then: The field becomes a repeated checkbox group.
    assert result.key == "permissions"
    assert result.label == "Permissions"
    assert result.type == "group"
    assert result.required is True
    assert result.for_each_record_in == "permissions"
    assert result.children == [
        FieldDefinition(key="{{id}}", label="{{name}}", type="checkbox"),
    ]


def test_from_pydantic_model_uses_defaults_and_preserves_field_order() -> None:
    # Given: A model without view configuration.
    # When: The view definition is generated.
    result = ViewDefinition.from_pydantic_model(Profile)

    # Then: Defaults and the model field order are preserved.
    assert result.version == 1
    assert result.record_label == "Profile"
    assert result.css_class is None
    assert [field.key for field in result.fields] == ["name", "address"]


def test_from_pydantic_model_uses_model_configuration() -> None:
    # Given: A model with view configuration.
    class ConfiguredProfile(Profile):
        __view_config__ = FormConfig(
            version=3,
            record_label="Profile view",
            css_class="compact",
        )

    # When: The view definition is generated.
    result = ViewDefinition.from_pydantic_model(ConfiguredProfile)

    # Then: Model configuration supplies the view metadata.
    assert result.version == 3
    assert result.record_label == "Profile view"
    assert result.css_class == "compact"


def test_from_pydantic_model_explicit_arguments_override_configuration() -> None:
    # Given: A model with non-default view configuration.
    class ConfiguredProfile(Profile):
        __view_config__ = FormConfig(
            version=3,
            record_label="Profile view",
            css_class="compact",
        )

    # When: Explicit overrides include false-like values.
    result = ViewDefinition.from_pydantic_model(
        ConfiguredProfile,
        version=0,
        title="",
        css_class="",
    )

    # Then: Explicit arguments take precedence over model configuration.
    assert result.version == 0
    assert result.record_label == ""
    assert result.css_class == ""
