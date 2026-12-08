from contextlib import asynccontextmanager

from fastapi import FastAPI

from ampf.dependency.dependency_registry import DependencyRegistry

from .app_config import AppConfig
from .app_state import AppState


def lifespan(config: AppConfig):
    DependencyRegistry.clear_objects()
    app_state = AppState.create(config)
    DependencyRegistry.add_all(app_state)

    @asynccontextmanager
    async def _lifespan(app: FastAPI):
        app.state.app_state = app_state
        async with app_state.manage_lifecycle(app):
            yield

    return _lifespan
