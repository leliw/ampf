from dataclasses import dataclass

from ampf.base.base_async_factory import BaseAsyncFactory
from ampf.fastapi.base_app_state import BaseAppState

from .app_config import AppConfig
# from .storage_def import STORAGE_DEF


@dataclass(kw_only=True)
class AppState(BaseAppState):
    config: AppConfig
    factory: BaseAsyncFactory

    @classmethod
    def create(cls, config: AppConfig) -> "AppState":
        if not config.production:
            from ampf.in_memory import InMemoryAsyncFactory

            factory = InMemoryAsyncFactory()
        else:
            raise ValueError("No factory setup!")
        # factory.register_collections(STORAGE_DEF)
        return cls(config=config, factory=factory)
