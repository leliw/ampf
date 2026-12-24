import logging
import time
from collections.abc import Generator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx2
import pytest
from fastapi import FastAPI, Request
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from ampf.base.base_async_factory import BaseAsyncFactory
from ampf.dependency.dependency_registry import DependencyRegistry
from ampf.gcp.gcp_pubsub_model import GcpPubsubRequest, GcpPubsubResponse
from ampf.in_memory import InMemoryAsyncFactory
from ampf.testing.api_test_client import ApiTestClient

_log = logging.getLogger(__name__)


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_nested_delimiter="__")

    version: str = "0.0.1"


@dataclass
class AppState:
    config: AppConfig
    httpx_async_client: httpx2.AsyncClient
    async_factory: BaseAsyncFactory

    @classmethod
    def create(cls, config: AppConfig):
        httpx_async_client = httpx2.AsyncClient()
        async_factory = InMemoryAsyncFactory()
        return cls(
            config=config,
            httpx_async_client=httpx_async_client,
            async_factory=async_factory,
        )


@pytest.fixture
def config() -> AppConfig:
    return AppConfig()


def lifespan(config: AppConfig):
    DependencyRegistry.clear_objects()
    app_state = AppState.create(config)
    DependencyRegistry.add_all(app_state)

    @asynccontextmanager
    async def _lifespan(app: FastAPI):
        app.state.app_state = app_state
        yield
        await app_state.httpx_async_client.aclose()

    return _lifespan


@pytest.fixture
def client(config: AppConfig) -> Generator[ApiTestClient]:
    app = FastAPI()

    @app.post("/pub-sub")
    async def handle_post(request: Request, pubsub_req: GcpPubsubRequest) -> GcpPubsubResponse:
        app: FastAPI = request.app
        app.state.last_message = pubsub_req.decoded_data(D)
        _log.warning(app.state.last_message)
        return GcpPubsubResponse(status="acknowledged", messageId=pubsub_req.message.messageId)

    @app.get("/last-message")
    async def handle_get(request: Request) -> D:
        app: FastAPI = request.app
        _log.warning(app.state.__dict__)
        return app.state.last_message

    @app.post("/pub-sub/resp")
    async def handle_post_resp(request: Request, pubsub_req: GcpPubsubRequest) -> GcpPubsubResponse:
        app: FastAPI = request.app
        app.state.last_resp = pubsub_req.decoded_data(D1)
        _log.warning(app.state.last_resp)
        return GcpPubsubResponse(status="acknowledged", messageId=pubsub_req.message.messageId)

    @app.get("/last-response")
    async def handle_get_resp(request: Request) -> D1:
        app: FastAPI = request.app
        _log.warning(app.state.__dict__)
        return app.state.last_resp

    app.router.lifespan_context = lifespan(config)
    with ApiTestClient(app) as client:
        yield client


class D(BaseModel):
    name: str = "D"


class D1(BaseModel):
    name1: str


def test_client_push_emulator(client: ApiTestClient):
    topic_id = "xxx"
    # Given: A topic
    topic = client.get_factory().create_topic(topic_id)
    # And: A push emulator
    with client.run_push_emulator("/pub-sub/", topic_id, D) as sub_emulator:
        # When: A message is published via topic
        topic.publish(D(name="X"))
        while not sub_emulator.is_finished(timeout=1):
            time.sleep(0.1)
    # Then: The message was sent via http to application
    m = client.get_typed("/last-message", 200, D)
    assert m.name == "X"


def test_client_req_resp_push_emulator(client: ApiTestClient):
    req_topic_id = "req-xxx"
    # Given: A topic
    req_topic = client.get_factory().create_topic(req_topic_id)
    # And: A push emulator
    with client.run_req_resp_push_emulator(
        "/pub-sub/resp", req_topic_id, D, lambda d: D1(name1=d.name)
    ) as push_emulator:
        # When: A message is published via topic
        req_topic.publish(D(name="X"))
        while not push_emulator.is_finished(timeout=1):
            time.sleep(0.1)
    # Then: The message was sent via http to application
    m = client.get_typed("/last-response", 200, D1)
    assert m.name1 == "X"
