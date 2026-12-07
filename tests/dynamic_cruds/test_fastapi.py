from collections.abc import Generator

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ampf.base.exceptions import KeyNotExistsException
from ampf.dynamic_cruds.dynamic_crud_model import CRUDDefinitionDTO, CRUDDefinitionHeader
from ampf.dynamic_cruds.dynamic_crud_router import create_crud_routers
from ampf.dynamic_cruds.dynamic_form_model import FormDefinition
from ampf.dynamic_cruds.dynamic_table_model import TableDefinition
from ampf.dynamic_cruds.dynamic_view_model import ViewDefinition
from ampf.testing.api_test_client import ApiTestClient

from ._fastapi.app_config import AppConfig
from ._fastapi.app_state import AppState
from ._fastapi.author_model import Author, AuthorCreate, AuthorUpdate, AuthorView
from ._fastapi.dependencies import lifespan
from ._fastapi.storage_def import CRUD_DEF, STORAGE_DEF


@pytest.fixture
def app_config() -> AppConfig:
    return AppConfig(production=False)

@pytest.fixture
def app(app_config: AppConfig) -> FastAPI:
    app = FastAPI(
        lifespan=lifespan(app_config),
        docs_url="/docs" if not app_config.production else None,
        redoc_url="/redoc" if not app_config.production else None,
        openapi_url="/openapi.json" if not app_config.production else None,
    )

    @app.exception_handler(KeyNotExistsException)
    async def exception_not_found_callback(request: Request, exc: KeyNotExistsException):
        return JSONResponse({"detail": "Not found"}, status_code=404)

    return app


@pytest.fixture
def client(app: FastAPI) -> Generator[ApiTestClient]:
    app.include_router(create_crud_routers(CRUD_DEF), prefix="/api")
    with ApiTestClient(app) as client:
        app_state: AppState = app.state.app_state
        app_state.factory.register_collections(STORAGE_DEF)
        yield client
        app_state.factory.get_sync_factory().drop_all()


def test_get_crud_definitions(client: ApiTestClient):
    # Given: A CRUD App
    # When: Get CRUD definition list
    cruds = client.get_typed_list("/api/definitions", 200, CRUDDefinitionHeader)
    # Then: Two cruds are returned
    assert len(cruds) == 2

def test_get_crud_definition(client: ApiTestClient):
    # Given: A CRUD App
    # When: Get CRUD definiton
    crud = client.get_typed("/api/definitions/authors", 200, CRUDDefinitionDTO)
    # Then: A table definition is returned
    assert crud.table



def test_get_all_empty(client: ApiTestClient):
    response = client.get("/api/authors")
    r = response.json()

    assert 200 == response.status_code
    assert 0 == len(r)


def test_post_get_patch_delete(client: ApiTestClient):
    # POST
    value_create = AuthorCreate(first_name="Stanislaw", last_name="Lem", biography="xx")
    value = client.post_typed("/api/authors", 201, Author, json=value_create)

    # GET
    r = client.get_typed(f"/api/authors/{value.id}", 200, Author)
    assert r.first_name == value_create.first_name
    assert r.last_name == value_create.last_name

    # GET View
    r = client.get_typed(f"/api/authors/{value.id}/view", 200, AuthorView)
    assert r.first_name == value_create.first_name
    assert r.last_name == value_create.last_name

    # PATCH
    value_update = AuthorUpdate(first_name="Stanisław")
    r = client.patch(f"/api/authors/{value.id}", 200, json=value_update)
    r = client.get_typed(f"/api/authors/{value.id}", 200, Author)
    assert r.first_name == value_update.first_name

    # DELETE
    client.delete(f"/api/authors/{value.id}", 204)
    client.get(f"/api/authors/{value.id}", 404)


def test_get_table_definition(client: ApiTestClient):
    # Given: An application
    # When: Get table definition
    d = client.get_typed("/api/authors/definitions/table", 200, TableDefinition)
    # Then: A definition is returned
    assert d.title == "Authors"
    assert d.actions == ["add", "edit", "delete"]
    assert len(d.columns) == 4


def test_get_form_definition(client: ApiTestClient):
    # Given: An application
    # When: Get form definition
    d = client.get_typed("/api/authors/definitions/form", 200, FormDefinition)
    # Then: A definition is returned
    assert d.record_label == "Author"
    assert len(d.fields) == 3


def test_get_view_definition(client: ApiTestClient):
    # Given: An application
    # When: Get form definition
    d = client.get_typed("/api/authors/definitions/view", 200, ViewDefinition)
    # Then: A definition is returned
    assert d.record_label == "Author"
    assert len(d.fields) == 5
