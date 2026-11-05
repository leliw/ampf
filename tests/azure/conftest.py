import logging
from pathlib import Path

import pytest
from dotenv import dotenv_values
from pydantic_settings import BaseSettings

_log = logging.getLogger(__name__)


class AppConfig(BaseSettings):
    cosmos_endpoint: str
    cosmos_key: str
    cosmos_database: str


def get_tests_path() -> Path:
    ret = Path(__file__).resolve()
    while ret.name != "tests":
        ret = ret.parent
    return ret


def get_env_path(env_name: str) -> Path:
    path = get_tests_path().parent
    if path.name == "backend":
        path = path.parent
    return (path / "infra" / "env" / env_name).resolve()


@pytest.fixture
def config(monkeypatch: pytest.MonkeyPatch) -> AppConfig:
    env_path = get_env_path("int")
    _log.info("env_dir: %s", env_path)
    for key, value in dotenv_values(env_path / ".env.app").items():
        if value is not None:
            monkeypatch.setenv(key, value)
    logging.getLogger("azure.cosmos").setLevel(logging.WARNING)
    return AppConfig()  # type: ignore


@pytest.fixture(scope="session")
def collection_name():
    return "tests-ampf-azure"
