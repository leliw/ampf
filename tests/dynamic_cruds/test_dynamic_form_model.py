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
    FormDefinition,
    FormFieldConfig,
    NonEmptyString,
)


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
    # Given: A model without form configuration.
    # When: The form definition is generated.
    result = FormDefinition.from_pydantic_model(Profile)

    # Then: Defaults and the model field order are preserved.
    assert result.version == 1
    assert result.record_label == "Profile"
    assert result.css_class is None
    assert [field.key for field in result.fields] == ["name", "address"]


def test_from_pydantic_model_uses_model_configuration() -> None:
    # Given: A model with form configuration.
    class ConfiguredProfile(Profile):
        __form_config__ = FormConfig(
            version=3,
            record_label="Profile form",
            css_class="compact",
        )

    # When: The form definition is generated.
    result = FormDefinition.from_pydantic_model(ConfiguredProfile)

    # Then: Model configuration supplies the form metadata.
    assert result.version == 3
    assert result.record_label == "Profile form"
    assert result.css_class == "compact"


def test_from_pydantic_model_explicit_arguments_override_configuration() -> None:
    # Given: A model with non-default form configuration.
    class ConfiguredProfile(Profile):
        __form_config__ = FormConfig(
            version=3,
            record_label="Profile form",
            css_class="compact",
        )

    # When: Explicit overrides include false-like values.
    result = FormDefinition.from_pydantic_model(
        ConfiguredProfile,
        version=0,
        title="",
        css_class="",
    )

    # Then: Explicit arguments take precedence over model configuration.
    assert result.version == 0
    assert result.record_label == ""
    assert result.css_class == ""


@pytest.mark.parametrize("key", ["name", "address.city"])
def test_update_field_updates_all_supported_properties(key: str) -> None:
    # Given: A form with root and nested fields.
    form = FormDefinition.from_pydantic_model(Profile)
    condition = FieldVisibilityCondition(field="enabled", equals=True)
    children = [FieldDefinition(key="child", label="Child")]

    # When: Every supported property is updated.
    form.update_field(
        key,
        label="Updated",
        placeholder="Enter a value",
        type="select",
        required=False,
        css_class="wide",
        options=["first", "second"],
        children=children,
        visible_if=condition,
        for_each_record_in="records",
    )

    # Then: The requested field contains all updated values.
    assert form.fields and form.fields[1].children
    target = form.fields[0] if key == "name" else form.fields[1].children[0]
    assert target.label == "Updated"
    assert target.placeholder == "Enter a value"
    assert target.type == "select"
    assert target.required is False
    assert target.css_class == "wide"
    assert target.options == ["first", "second"]
    assert target.children == children
    assert target.visible_if == condition
    assert target.for_each_record_in == "records"


def test_update_field_preserves_unspecified_properties() -> None:
    # Given: A form with a nested group.
    form = FormDefinition.from_pydantic_model(Profile)
    original = form.model_copy(deep=True)

    # When: No updates are supplied.
    form.update_field("address")

    # Then: All form properties remain unchanged.
    assert form == original


def test_update_field_accepts_empty_values() -> None:
    # Given: A required field.
    form = FormDefinition.from_pydantic_model(Profile)

    # When: Empty strings, lists, and False are supplied.
    form.update_field(
        "name",
        label="",
        placeholder="",
        required=False,
        css_class="",
        options=[],
        children=[],
        for_each_record_in="",
    )

    # Then: False-like values are applied rather than ignored.
    target = form.fields[0]
    assert target.label == ""
    assert target.placeholder == ""
    assert target.required is False
    assert target.css_class == ""
    assert target.options == []
    assert target.children == []
    assert target.for_each_record_in == ""


@pytest.mark.parametrize(
    ("key", "message"),
    [
        ("", "Invalid field path"),
        (".name", "Invalid field path"),
        ("name.", "Invalid field path"),
        ("address..city", "Invalid field path"),
        ("missing", "missing field 'missing'"),
        ("address.missing", "missing field 'address.missing'"),
        ("name.child", "field 'name' has no children"),
    ],
)
def test_update_field_rejects_invalid_or_missing_paths(
    key: str,
    message: str,
) -> None:
    # Given: A form and an invalid or nonexistent field path.
    form = FormDefinition.from_pydantic_model(Profile)
    original = form.model_copy(deep=True)

    # When: An update is attempted for that path.
    with pytest.raises(KeyError) as exc_info:
        form.update_field(key, label="Updated")

    # Then: A descriptive error is raised without modifying the form.
    assert message in str(exc_info.value)
    assert form == original

@pytest.mark.parametrize(
    ("annotation", "expected_item_type", "expected_options"),
    [
        (list, "text", None),
        (list[Any], "text", None),
        (list[str], "text", None),
        (list[NonEmptyString], "text", None),
        (list[bool], "checkbox", None),
        (list[int], "number", None),
        (list[float], "number", None),
        (list[date], "date", None),
        (list[datetime], "date", None),
        (list[AnyUrl], "url", None),
        (list[Url], "url", None),
        (list[Status], "radio", ["active", "inactive"]),
        (list[str] | None, "text", None),
        (list[int | None], "number", None),
        (Annotated[list[int] | None, "metadata"], "number", None),
    ],
)
def test_from_field_info_generates_list_items(
    annotation: Any,
    expected_item_type: str,
    expected_options: list[str] | None,
) -> None:
    # Given: A required list field.
    model = create_model("Example", values=(annotation, ...))

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info(
        "values",
        model.model_fields["values"],
    )

    # Then: The list has a definition describing a single item.
    assert result.key == "values"
    assert result.label == "values"
    assert result.type == "list"
    assert result.required is True
    assert result.children is None
    assert result.options is None
    assert result.items is not None
    assert result.items.key == "{{index}}"
    assert result.items.label == "{{index}}"
    assert result.items.type == expected_item_type
    assert result.items.options == expected_options


@pytest.mark.parametrize(
    "annotation",
    [list[Address], list[Address] | None, list[Address | None]],
)
def test_from_field_info_generates_list_of_nested_models(
    annotation: Any,
) -> None:
    # Given: A list whose items are nested Pydantic models.
    model = create_model("Example", addresses=(annotation, ...))

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info(
        "addresses",
        model.model_fields["addresses"],
    )

    # Then: Each item is a group with ordered model fields.
    assert result.type == "list"
    assert result.children is None
    assert result.items is not None
    assert result.items.type == "group"
    assert result.items.children is not None

    children = result.items.children
    assert [child.key for child in children] == ["city", "postal_code"]
    assert children[0].label == "City"
    assert children[0].type == "text"
    assert children[0].required is True
    assert children[1].type == "text"
    assert children[1].required is False


def test_from_field_info_generates_nested_lists() -> None:
    # Given: A list containing lists of integers.
    model = create_model("Example", matrix=(list[list[int]], ...))

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info(
        "matrix",
        model.model_fields["matrix"],
    )

    # Then: Item definitions recursively describe both list levels.
    assert result.type == "list"
    assert result.items is not None
    assert result.items.type == "list"
    assert result.items.items is not None
    assert result.items.items.type == "number"
    assert result.items.items.items is None


def test_from_field_info_applies_list_configuration() -> None:
    # Given: A defaulted list field with explicit form configuration.
    config = FormFieldConfig(
        placeholder="Add a tag",
        required=True,
        css_class="wide",
        visible_if=("enabled", "==", True),
    )
    model = create_model(
        "Example",
        tags=(
            Annotated[list[str], config],
            Field(default_factory=list, title="Tags"),
        ),
    )

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info(
        "tags",
        model.model_fields["tags"],
    )

    # Then: List configuration is applied without losing item inference.
    assert result.label == "Tags"
    assert result.type == "list"
    assert result.required is True
    assert result.placeholder == "Add a tag"
    assert result.css_class == "wide"
    assert result.visible_if == FieldVisibilityCondition(
        field="enabled",
        equals=True,
    )
    assert result.items is not None
    assert result.items.type == "text"
    assert result.items.placeholder is None
    assert result.items.css_class is None
    assert result.items.visible_if is None


def test_from_field_info_applies_list_item_configuration() -> None:
    # Given: Configuration attached to the item annotation, not the list.
    item_config = FormFieldConfig(
        type="select",
        placeholder="Choose a status",
        css_class="item",
        options=("active",),
    )
    model = create_model(
        "Example",
        statuses=(list[Annotated[Status, item_config]], ...),
    )

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info(
        "statuses",
        model.model_fields["statuses"],
    )

    # Then: Item configuration overrides inference only for the item.
    assert result.type == "list"
    assert result.placeholder is None
    assert result.css_class is None
    assert result.options is None
    assert result.items is not None
    assert result.items.type == "select"
    assert result.items.placeholder == "Choose a status"
    assert result.items.css_class == "item"
    assert result.items.options == ["active"]


def test_from_field_info_non_list_has_no_items() -> None:
    # Given: A field that is not a list.
    model = create_model("Example", value=(str, ...))

    # When: The field definition is generated.
    result = FieldDefinition.from_field_info(
        "value",
        model.model_fields["value"],
    )

    # Then: No list item definition is generated.
    assert result.items is None


def test_from_pydantic_model_preserves_list_definitions_in_json() -> None:
    # Given: A model containing scalar and object lists.
    class Collection(BaseModel):
        tags: list[str] = Field(default_factory=list)
        addresses: list[Address] = Field(default_factory=list)

    # When: The generated form is serialized and deserialized.
    form = FormDefinition.from_pydantic_model(Collection)
    payload = form.model_dump(mode="json")
    restored = FormDefinition.model_validate_json(form.model_dump_json())

    # Then: List definitions and their nested items survive serialization.
    assert [field["key"] for field in payload["fields"]] == [
        "tags",
        "addresses",
    ]

    tags, addresses = payload["fields"]
    assert tags["type"] == "list"
    assert tags["required"] is False
    assert tags["items"]["type"] == "text"

    assert addresses["type"] == "list"
    assert addresses["required"] is False
    assert addresses["items"]["type"] == "group"
    assert [
        child["key"] for child in addresses["items"]["children"]
    ] == ["city", "postal_code"]

    assert restored == form
