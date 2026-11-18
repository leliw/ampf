from datetime import date, datetime
from typing import Annotated, Optional

import pytest
from pydantic import AnyUrl, BaseModel, Field, ValidationError, create_model
from pydantic.fields import FieldInfo
from pydantic_core import Url

from ampf.dynamic_cruds.dynamic_form_model import FieldDefinition, FormDefinition
from ampf.dynamic_cruds.dynamic_table_model import (
    ColumnDefinition,
    ColumnType,
    TableConfig,
    TableDefinition,
)


class SampleModel(BaseModel):
    text_value: str
    optional_number: int | None = None
    annotated_date: Annotated[date, Field(description="A date")]
    date_time: datetime
    boolean_value: bool
    float_value: float
    url_value: AnyUrl
    titled_value: str = Field(title="Custom title")
    unsupported_union: str | int


def test_string_field_is_mapped_to_text():
    field_info = SampleModel.model_fields["text_value"]

    column = ColumnDefinition.from_field_info("text_value", field_info)

    assert column == ColumnDefinition(
        key="text_value",
        label="text_value",
        type="text",
        sortable=True,
    )


def test_optional_number_field_is_unwrapped_and_mapped_to_number():
    field_info = SampleModel.model_fields["optional_number"]

    column = ColumnDefinition.from_field_info("optional_number", field_info)

    assert column.key == "optional_number"
    assert column.label == "optional_number"
    assert column.type == "number"
    assert column.sortable is True


def test_annotated_date_field_is_unwrapped_and_mapped_to_date():
    field_info = SampleModel.model_fields["annotated_date"]

    column = ColumnDefinition.from_field_info("annotated_date", field_info)

    assert column.type == "date"


def test_datetime_field_is_mapped_to_date():
    field_info = SampleModel.model_fields["date_time"]

    column = ColumnDefinition.from_field_info("date_time", field_info)

    assert column.type == "date"


def test_boolean_field_is_mapped_to_checkbox():
    field_info = SampleModel.model_fields["boolean_value"]

    column = ColumnDefinition.from_field_info("boolean_value", field_info)

    assert column.type == "checkbox"


def test_float_field_is_mapped_to_number():
    field_info = SampleModel.model_fields["float_value"]

    column = ColumnDefinition.from_field_info("float_value", field_info)

    assert column.type == "number"


def test_url_field_is_mapped_to_url():
    field_info = SampleModel.model_fields["url_value"]

    column = ColumnDefinition.from_field_info("url_value", field_info)

    assert column.type == "url"


def test_field_title_is_used_as_column_label():
    field_info = SampleModel.model_fields["titled_value"]

    column = ColumnDefinition.from_field_info("titled_value", field_info)

    assert column.label == "Custom title"


def test_field_without_title_uses_key_as_label():
    field_info = SampleModel.model_fields["text_value"]

    column = ColumnDefinition.from_field_info("custom_key", field_info)

    assert column.key == "custom_key"
    assert column.label == "custom_key"


def test_union_with_multiple_non_none_types_falls_back_to_text():
    field_info = SampleModel.model_fields["unsupported_union"]

    column = ColumnDefinition.from_field_info("unsupported_union", field_info)

    assert column.type == "text"


def test_column_definition_defaults():
    column = ColumnDefinition(
        key="name",
        label="Name",
    )

    assert column.type == "text"
    assert column.sortable is True


def test_column_definition_accepts_all_supported_types():
    supported_types: list[ColumnType] = [
        "text",
        "textarea",
        "number",
        "date",
        "select",
        "radio",
        "checkbox",
        "url",
    ]

    for column_type in supported_types:
        column = ColumnDefinition(
            key="field",
            label="Field",
            type=column_type,
        )

        assert column.type == column_type


def test_table_definition_defaults():
    table = TableDefinition(
        columns=[
            ColumnDefinition(
                key="name",
                label="Name",
            )
        ]
    )

    assert table.version is None
    assert table.title is None
    assert table.icon is None
    assert table.actions == ["add", "edit", "delete"]
    assert len(table.columns) == 1


def test_table_definition_accepts_custom_values():
    column = ColumnDefinition(
        key="name",
        label="Name",
        type="text",
        sortable=False,
    )

    table = TableDefinition(
        version=2,
        title="Users",
        icon="people",
        actions=["add", "edit"],
        columns=[column],
    )

    assert table.version == 2
    assert table.title == "Users"
    assert table.icon == "people"
    assert table.actions == ["add", "edit"]
    assert table.columns == [column]


def test_table_definition_actions_are_not_shared_between_instances():
    columns = [
        ColumnDefinition(
            key="name",
            label="Name",
        )
    ]

    first_table = TableDefinition(columns=columns)
    second_table = TableDefinition(columns=columns)

    first_table.actions.append("export")

    assert first_table.actions == ["add", "edit", "delete", "export"]
    assert second_table.actions == ["add", "edit", "delete"]


def _make_form() -> FormDefinition:
    return FormDefinition(
        version=2,
        record_label="Sample form",
        fields=[
            FieldDefinition(key="name", label="Name", type="text"),
            FieldDefinition(key="age", label="Age", type="number"),
        ],
    )


def _make_table_model(config: TableConfig | None = None) -> type[BaseModel]:
    model = create_model(
        "TableSampleModel",
        first=(str, ...),
        second=(int, ...),
        third=(bool, ...),
    )
    if config is not None:
        setattr(model, "__table_config__", config)  # noqa: B010
    return model


@pytest.mark.parametrize(
    "field_type",
    ["text", "textarea", "number", "date", "select", "radio", "checkbox", "url"],
)
def test_from_form_field_preserves_key_label_and_type(field_type: ColumnType):
    # Given: A form field with a custom key, label, and supported type.
    form_field = FieldDefinition(
        key="custom_key",
        label="Custom label",
        type=field_type,
    )

    # When: The form field is converted to a table column.
    column = ColumnDefinition.from_form_field(form_field)

    # Then: The field properties are preserved and sorting is enabled.
    assert column == ColumnDefinition(
        key="custom_key",
        label="Custom label",
        type=field_type,
        sortable=True,
    )


def test_from_form_field_rejects_group():
    # Given: A form field representing a group.
    form_field = FieldDefinition(
        key="details",
        label="Details",
        type="group",
    )

    # When: The group is converted to a table column.
    # Then: A ValueError explains that groups cannot be table columns.
    with pytest.raises(
        ValueError,
        match=r"^Group fields cannot be used as table columns\.$",
    ):
        ColumnDefinition.from_form_field(form_field)


def test_from_form_definition_skips_groups_and_preserves_column_order():
    # Given: A form containing a group between two ordinary fields.
    form = FormDefinition(
        version=1,
        record_label="X",
        fields=[
            FieldDefinition(key="name", label="Name", type="text"),
            FieldDefinition(key="details", label="Details", type="group"),
            FieldDefinition(key="age", label="Age", type="number"),
        ],
    )

    # When: The form is converted to a table.
    table = TableDefinition.from_form_definition(form)

    # Then: The group is excluded and the remaining columns retain their order.
    assert table.columns == [
        ColumnDefinition(key="name", label="Name", type="text"),
        ColumnDefinition(key="age", label="Age", type="number"),
    ]


def test_from_form_definition_inherits_metadata_and_default_actions():
    # Given: A form with a version and title.
    form = _make_form()

    # When: The table is created without explicit metadata or actions.
    table = TableDefinition.from_form_definition(form)

    # Then: Form metadata is inherited and table defaults are applied.
    assert table.version == 2
    assert table.title == "Sample form"
    assert table.icon is None
    assert table.actions == ["add", "edit", "delete"]


def test_from_form_definition_explicit_arguments_override_defaults():
    # Given: A form with its own version and title.
    form = _make_form()

    # When: Explicit table metadata and actions are provided.
    table = TableDefinition.from_form_definition(
        form,
        version=3,
        title="Custom table",
        icon="people",
        actions=["export"],
    )

    # Then: All explicit values are used.
    assert table.version == 3
    assert table.title == "Custom table"
    assert table.icon == "people"
    assert table.actions == ["export"]


def test_from_form_definition_preserves_empty_actions():
    # Given: A form and an explicitly empty list of actions.
    form = _make_form()

    # When: The table is created with no actions.
    table = TableDefinition.from_form_definition(form, actions=[])

    # Then: Default actions are not substituted.
    assert table.actions == []


def test_from_form_definition_with_only_groups_has_no_columns():
    # Given: A form containing only group fields.
    form = FormDefinition(
        version=1,
        record_label="X",
        fields=[
            FieldDefinition(key="first", label="First group", type="group"),
            FieldDefinition(key="second", label="Second group", type="group"),
        ],
    )

    # When: The form is converted to a table.
    table = TableDefinition.from_form_definition(form)

    # Then: No table columns are generated.
    assert table.columns == []


def test_from_pydantic_model_without_config_uses_defaults():
    # Given: A Pydantic model without table configuration.
    model = _make_table_model()

    # When: The model is converted to a table without explicit arguments.
    table = TableDefinition.from_pydantic_model(model)

    # Then: Default metadata and actions are used and all fields become columns.
    assert table.version is None
    assert table.title == "TableSampleModel"
    assert table.icon is None
    assert table.actions == ["add", "edit", "delete"]
    assert table.columns == [
        ColumnDefinition(key="first", label="first", type="text"),
        ColumnDefinition(key="second", label="second", type="number"),
        ColumnDefinition(key="third", label="third", type="checkbox"),
    ]


def test_from_pydantic_model_uses_table_config():
    # Given: A model with configured table metadata and actions.
    model = _make_table_model(
        TableConfig(
            version=2,
            title="Configured table",
            icon="settings",
            actions=["view", "export"],
        )
    )

    # When: The table is created without explicit overrides.
    table = TableDefinition.from_pydantic_model(model)

    # Then: The configuration values are used.
    assert table.version == 2
    assert table.title == "Configured table"
    assert table.icon == "settings"
    assert table.actions == ["view", "export"]


@pytest.mark.parametrize(
    ("version", "title", "icon", "actions"),
    [
        (3, "Custom table", "people", ["export"]),
        (0, "", "", []),
    ],
)
def test_from_pydantic_model_explicit_arguments_override_config(
    version: int,
    title: str,
    icon: str,
    actions: list[str],
):
    # Given: A model with configured metadata and actions.
    model = _make_table_model(
        TableConfig(
            version=2,
            title="Configured table",
            icon="settings",
            actions=["view"],
        )
    )

    # When: Explicit overrides are supplied, including potentially falsy values.
    table = TableDefinition.from_pydantic_model(
        model,
        version=version,
        title=title,
        icon=icon,
        actions=actions,
    )

    # Then: Explicit values take precedence over the configuration.
    assert table.version == version
    assert table.title == title
    assert table.icon == icon
    assert table.actions == actions


def test_from_pydantic_model_hides_configured_columns_and_preserves_order():
    # Given: A model configured to hide its middle field.
    model = _make_table_model(TableConfig(hidden_columns=("second",)))

    # When: The model is converted to a table.
    table = TableDefinition.from_pydantic_model(model)

    # Then: The hidden field is excluded and the remaining order is preserved.
    assert [column.key for column in table.columns] == ["first", "third"]


def test_from_pydantic_model_ignores_unknown_hidden_columns():
    # Given: A configuration referencing a nonexistent field.
    model = _make_table_model(TableConfig(hidden_columns=("missing_field",)))

    # When: The model is converted to a table.
    table = TableDefinition.from_pydantic_model(model)

    # Then: Existing fields remain available without an exception.
    assert [column.key for column in table.columns] == [
        "first",
        "second",
        "third",
    ]


def test_from_pydantic_model_can_hide_all_columns():
    # Given: A configuration hiding every model field.
    model = _make_table_model(TableConfig(hidden_columns=("first", "second", "third")))

    # When: The model is converted to a table.
    table = TableDefinition.from_pydantic_model(model)

    # Then: The table has no columns.
    assert table.columns == []


def test_from_pydantic_model_preserves_empty_actions_argument():
    # Given: A model with nonempty configured actions.
    model = _make_table_model(TableConfig(actions=["view", "export"]))

    # When: An explicitly empty list of actions is supplied.
    table = TableDefinition.from_pydantic_model(model, actions=[])

    # Then: The explicit empty list overrides the configured actions.
    assert table.actions == []


def test_from_pydantic_model_actions_are_not_shared_with_config():
    # Given: Two tables created from the same configuration.
    config = TableConfig(actions=["view", "export"])
    model = _make_table_model(config)
    first_table = TableDefinition.from_pydantic_model(model)
    second_table = TableDefinition.from_pydantic_model(model)

    # When: The first table's actions are modified.
    first_table.actions.append("delete")

    # Then: Neither the second table nor the configuration is modified.
    assert first_table.actions == ["view", "export", "delete"]
    assert second_table.actions == ["view", "export"]
    assert config.actions == ["view", "export"]


def test_typing_optional_field_is_unwrapped():
    # Given: A field declared using typing.Optional rather than a PEP 604 union.
    class OptionalModel(BaseModel):
        value: Optional[int] = None  # noqa: UP045

    field_info = OptionalModel.model_fields["value"]

    # When: The field is converted to a table column.
    column = ColumnDefinition.from_field_info("value", field_info)

    # Then: The optional integer is mapped to a number column.
    assert column.type == "number"


def test_optional_union_with_multiple_non_none_types_falls_back_to_text():
    # Given: An optional union containing multiple non-None types.
    class UnionModel(BaseModel):
        value: int | float | None = None

    field_info = UnionModel.model_fields["value"]

    # When: The field is converted to a table column.
    column = ColumnDefinition.from_field_info("value", field_info)

    # Then: The ambiguous union falls back to text.
    assert column.type == "text"


@pytest.mark.parametrize(
    "annotation",
    [list[str], dict[str, int], SampleModel],
    ids=["list", "dictionary", "nested_model"],
)
def test_unsupported_field_types_fall_back_to_text(annotation):
    # Given: A Pydantic field with an unsupported column annotation.
    model = create_model("UnsupportedFieldModel", value=(annotation, ...))
    field_info = model.model_fields["value"]

    # When: The field is converted to a table column.
    column = ColumnDefinition.from_field_info("value", field_info)

    # Then: Conversion succeeds and the type falls back to text.
    assert column.type == "text"


def test_pydantic_core_url_field_is_mapped_to_url():
    # Given: Field metadata annotated with pydantic_core.Url.
    field_info = FieldInfo(annotation=Url)

    # When: The field is converted to a table column.
    column = ColumnDefinition.from_field_info("link", field_info)

    # Then: The core URL type is mapped to a URL column.
    assert column.type == "url"


def test_column_definition_rejects_unsupported_type():
    # Given: A column type outside the supported literal values.
    unsupported_type = "unsupported"

    # When: A column is created with that type.
    # Then: Pydantic reports a validation error for the type field.
    with pytest.raises(ValidationError) as exc_info:
        ColumnDefinition(
            key="value",
            label="Value",
            type=unsupported_type,  # type: ignore
        )

    assert any(error["loc"] == ("type",) and error["type"] == "literal_error" for error in exc_info.value.errors())


def test_from_form_definition_preserves_zero_version_override():
    # Given: A form with a nonzero version.
    form = _make_form()

    # When: Zero is explicitly supplied as the table version.
    table = TableDefinition.from_form_definition(form, version=0)

    # Then: Zero is preserved rather than replaced by the form version.
    assert table.version == 0


def test_from_form_definition_preserves_empty_title_override():
    # Given: A form with a nonempty title.
    form = _make_form()

    # When: An empty string is explicitly supplied as the table title.
    table = TableDefinition.from_form_definition(form, title="")

    # Then: The empty string is preserved rather than replaced by the form title.
    assert table.title == ""


def test_from_pydantic_model_preserves_empty_actions_from_config():
    # Given: A model configured with no table actions.
    model = _make_table_model(TableConfig(actions=[]))

    # When: The table is created without an explicit actions argument.
    table = TableDefinition.from_pydantic_model(model)

    # Then: The configured empty list is preserved instead of using defaults.
    assert table.actions == []


@pytest.mark.parametrize("parents", [None, {}, {"systems": {"id": "parent-1", "name": "Parent system"}}])
def test_from_pydantic_model_preserves_parents(parents):
    model = _make_table_model()

    table = TableDefinition.from_pydantic_model(model, parents=parents)

    assert table.parents == parents
    restored = TableDefinition.model_validate_json(table.model_dump_json())
    assert restored.parents == parents


def test_table_definition_parents_default_to_none():
    table = TableDefinition(columns=[])

    assert table.parents is None


def test_table_definition_parents_are_not_shared_between_instances():
    parents = {"systems": {"id": "parent-1", "name": "Original"}}
    model = _make_table_model()
    first = TableDefinition.from_pydantic_model(model, parents=parents)
    second = TableDefinition.from_pydantic_model(model, parents=parents)

    assert first.parents is not None
    first.parents["systems"]["name"] = "Changed"

    assert second.parents == {
        "systems": {"id": "parent-1", "name": "Original"},
    }
    assert parents["systems"]["name"] == "Original"
