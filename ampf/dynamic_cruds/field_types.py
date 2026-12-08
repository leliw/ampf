from typing import Literal

BuiltInColumnType = Literal["text", "textarea", "number", "date", "select", "radio", "checkbox", "url"]

BuiltInFieldType = Literal[
    "text", "textarea", "markdown", "number", "date", "select", "checkbox", "radio", "url", "group", "list"
]

ColumnType = BuiltInColumnType | str
FieldType = BuiltInFieldType | str
