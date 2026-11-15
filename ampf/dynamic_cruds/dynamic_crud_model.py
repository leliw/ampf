from pydantic import BaseModel, Field


class SelectOption(BaseModel):
    id: str
    label: str


class CRUDDefinitionHeader(BaseModel):
    key: str
    version: int = Field(gt=0)
    title: str
    icon: str | None = None
