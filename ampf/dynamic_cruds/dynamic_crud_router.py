from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from ampf.fastapi import JsonStreamingResponse

from .crud_definition import CRUDDefinition
from .dynamic_crud_model import CRUDDefinitionDTO, CRUDDefinitionHeader, SelectOption
from .dynamic_crud_service import DynamicCRUDService
from .dynamic_form_model import FormDefinition
from .dynamic_table_model import TableDefinition
from .dynamic_view_model import ViewDefinition


def create_crud_routers(crud_definitions: list[CRUDDefinition]) -> APIRouter:
    router = APIRouter()

    def get_crud_def(crud_name) -> CRUDDefinition:
        for d in crud_definitions:
            if d.key == crud_name:
                return d
        raise HTTPException(status.HTTP_404_NOT_FOUND)

    async def get_headers() -> list[CRUDDefinitionHeader]:
        return [CRUDDefinitionHeader(name=c.key, title=c.title, icon=c.icon) for c in crud_definitions]

    async def get(crud_name: str) -> CRUDDefinitionDTO:
        d = get_crud_def(crud_name)
        return CRUDDefinitionDTO(name=d.key, title=d.title, icon=d.icon, table=d.table, form=d.form, view=d.view)

    router.add_api_route(
        "/definitions",
        get_headers,
        methods=["GET"],
        tags=["CRUD Definitions"],
        name="get_crud_definitions",
        response_model=list[CRUDDefinitionHeader],
        response_model_exclude_none=True,
    )

    router.add_api_route(
        "/definitions/{crud_name}",
        get,
        methods=["GET"],
        tags=["CRUD Definitions"],
        name="get_crud_definition",
        response_model=CRUDDefinitionDTO,
        response_model_exclude_none=True,
    )

    for crud_definition in crud_definitions:
        router.include_router(create_crud_router(crud_definition), prefix=f"/{crud_definition.key}")

    return router


def create_crud_router(crud_definition: CRUDDefinition) -> APIRouter:
    router = APIRouter(tags=[crud_definition.key])
    item_path = "/{id}"

    def get_service() -> DynamicCRUDService:
        return crud_definition.get_service()

    def get_definition_table():
        return get_service().get_table_definition()

    def get_definition_form():
        return get_service().get_form_definition()

    def get_definition_view():
        return get_service().get_view_definition()

    async def create(value_create: Any):
        return await get_service().create(value_create)

    async def get_headers():
        return JsonStreamingResponse(get_service().get_headers())

    async def get_options():
        return JsonStreamingResponse(get_service().get_options())

    async def get(id: UUID):
        return await get_service().get(id)

    async def get_view(id: UUID):
        return await get_service().get_view(id)

    async def update(id: UUID, value_update: Any):
        return await get_service().update(id, value_update)

    async def delete(id: UUID):
        return await get_service().delete(id)

    router.add_api_route(
        "/definitions/table",
        get_definition_table,
        methods=["GET"],
        name=f"{crud_definition.key}_table_definition",
        response_model=TableDefinition,
        response_model_exclude_none=True,
    )
    router.add_api_route(
        "",
        get_headers,
        methods=["GET"],
        name=f"{crud_definition.key}_headers",
        response_model=list[crud_definition.header_class],
    )
    router.add_api_route(
        "/options",
        get_options,
        methods=["GET"],
        name=f"{crud_definition.key}_options",
        response_model=list[SelectOption],
    )
    if crud_definition.create_class is not None:
        create.__annotations__["value_create"] = crud_definition.create_class

        router.add_api_route(
            "/definitions/form",
            get_definition_form,
            methods=["GET"],
            name=f"{crud_definition.key}_form_definition",
            response_model=FormDefinition,
            response_model_exclude_none=True,
        )
        router.add_api_route(
            "",
            create,
            methods=["POST"],
            name=f"{crud_definition.key}_create",
            status_code=status.HTTP_201_CREATED,
            response_model=crud_definition.record_class,
        )
    if crud_definition.view_class is not None:
        router.add_api_route(
            "/definitions/view",
            get_definition_view,
            methods=["GET"],
            name=f"{crud_definition.key}_view_definition",
            response_model=ViewDefinition,
            response_model_exclude_none=True,
        )
        router.add_api_route(
            f"{item_path}/view",
            get_view,
            methods=["GET"],
            name=f"{crud_definition.key}_get_view",
            response_model=crud_definition.view_class,
        )
    if crud_definition.update_class is not None:
        update.__annotations__["value_update"] = crud_definition.update_class

        router.add_api_route(
            item_path,
            update,
            methods=["PATCH"],
            name=f"{crud_definition.key}_update",
            response_model=crud_definition.record_class,
        )
    router.add_api_route(
        item_path,
        get,
        methods=["GET"],
        name=f"{crud_definition.key}_get",
        response_model=crud_definition.record_class,
    )
    router.add_api_route(
        item_path,
        delete,
        methods=["DELETE"],
        name=f"{crud_definition.key}_delete",
        status_code=204,
    )

    return router
