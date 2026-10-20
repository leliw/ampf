from datetime import date, datetime
from typing import Annotated

from pydantic import AnyUrl, BaseModel, Field

from ampf.dynamic_cruds.dynamic_table_model import (
    ColumnDefinition,
    ColumnType,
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
