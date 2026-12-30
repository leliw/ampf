from collections.abc import Callable, Generator
from contextlib import contextmanager
from json import JSONDecodeError
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from httpx2 import URL, Response
from pydantic import BaseModel

from ampf.base.base_async_factory import BaseAsyncFactory
from ampf.base.base_push_emulator import BasePushEmulator
from ampf.mimetypes import get_content_type
from ampf.testing.req_resp_push_emulator import ReqRespPushEmulator


class ApiTestClient(TestClient):
    def _assert_response(self, response: Response, status_code: int | None = None) -> None:
        if status_code is not None and response.status_code != status_code:
            try:
                r = response.json()
            except JSONDecodeError:
                r = response.text
            assert response.status_code == status_code, (
                f"Expected status code {status_code}, got {response.status_code}: {r}"
            )

    def get(self, url: str | URL | Path, status_code: int | None = None, **kwargs) -> Response:
        if isinstance(url, Path):
            url = str(url)
        response = super().get(url, **kwargs)
        self._assert_response(response, status_code)
        return response

    def get_typed[T: BaseModel](self, url: str | URL | Path, status_code: int, ret_clazz: type[T], **kwargs) -> T:
        response = self.get(url, status_code=status_code, **kwargs)
        resp = response.json()
        return ret_clazz.model_validate(resp)

    def get_typed_list[T: BaseModel](
        self, url: str | URL | Path, status_code: int, ret_clazz: type[T], **kwargs
    ) -> list[T]:
        response = self.get(url, status_code=status_code, **kwargs)
        resp = response.json()
        if not isinstance(resp, list):
            raise TypeError("Response is not a list")
        return [ret_clazz.model_validate(item) for item in resp]

    def _prepare_parameters(self, kwargs):
        if "json" in kwargs and isinstance(kwargs["json"], BaseModel):
            kwargs["json"] = kwargs["json"].model_dump(mode="json", include=kwargs["json"].model_fields_set)
        if "data" in kwargs and isinstance(kwargs["data"], BaseModel):
            kwargs["data"] = kwargs["data"].model_dump(mode="json", include=kwargs["data"].model_fields_set)
        if "file" in kwargs and isinstance(kwargs["file"], Path):
            kwargs["files"] = self.read_request_file(kwargs.pop("file"))
        if "file" in kwargs and kwargs["file"] is None:
            kwargs.pop("file")

    def post(
        self, url: str | URL | Path, status_code: int | None = None, **kwargs
    ) -> Response:
        if isinstance(url, Path):
            url = str(url)
        self._prepare_parameters(kwargs)
        response = super().post(url, **kwargs)
        self._assert_response(response, status_code)
        return response

    def post_typed[T: BaseModel](self, url: str | URL | Path, status_code: int, ret_clazz: type[T], file: Path | None = None, **kwargs) -> T:
        response = self.post(url, status_code=status_code, file=file, **kwargs)
        resp = response.json()
        return ret_clazz.model_validate(resp)

    def post_typed_list[T: BaseModel](
        self, url: str | URL | Path, status_code: int, ret_clazz: type[T], file: Path | None = None, **kwargs, 
    ) -> list[T]:
        response = self.post(url, status_code=status_code, file=file, **kwargs)
        resp = response.json()
        if not isinstance(resp, list):
            raise TypeError("Response is not a list")
        return [ret_clazz.model_validate(item) for item in resp]

    def put(self, url: str | URL | Path, status_code: int | None = None, **kwargs) -> Response:
        if isinstance(url, Path):
            url = str(url)
        self._prepare_parameters(kwargs)
        response = super().put(url, **kwargs)
        self._assert_response(response, status_code)
        return response

    def put_typed[T: BaseModel](self, url: str | URL | Path, status_code: int, ret_clazz: type[T], **kwargs) -> T:
        response = self.put(url, status_code=status_code, **kwargs)
        resp = response.json()
        return ret_clazz.model_validate(resp)

    def patch(self, url: str | URL | Path, status_code: int | None = None, **kwargs) -> Response:
        if isinstance(url, Path):
            url = str(url)
        self._prepare_parameters(kwargs)
        response = super().patch(url, **kwargs)
        self._assert_response(response, status_code)
        return response

    def patch_typed[T: BaseModel](self, url: str | URL | Path, status_code: int, ret_clazz: type[T], **kwargs) -> T:
        response = self.patch(url, status_code=status_code, **kwargs)
        resp = response.json()
        return ret_clazz.model_validate(resp)

    def delete(self, url: str | URL | Path, status_code: int | None = None, **kwargs) -> Response:
        if isinstance(url, Path):
            url = str(url)
        response = super().delete(url, **kwargs)
        self._assert_response(response, status_code)
        return response

    def get_factory(self) -> BaseAsyncFactory:
        app_state = self.app.state.app_state  # pyright: ignore[reportAttributeAccessIssue]
        if hasattr(app_state, "factory") and isinstance(app_state.factory, BaseAsyncFactory):
            return app_state.factory
        if hasattr(app_state, "async_factory") and isinstance(app_state.async_factory, BaseAsyncFactory):
            return app_state.async_factory
        raise ValueError(
            "Factory not found in app state. Ensure that the factory is set in the app state before using ApiTestClient."
        )

    @contextmanager
    def run_push_emulator(
        self, endpoint_url: str, topic_id: str, clazz: type[BaseModel] | None = None
    ) -> Generator[BasePushEmulator]:
        topic = self.get_factory().create_topic(topic_id)
        subscription = topic.create_subscription()
        emulator = BasePushEmulator(subscription, clazz)
        with emulator.run_push_emulator(self, endpoint_url) as emu:
            yield emu

    @contextmanager
    def run_req_resp_push_emulator[I: BaseModel, O: BaseModel](
        self,
        endpoint_url: str,
        req_topic_id: str,
        req_clazz: type[I],
        resp_mapper: Callable[[I], O],
    ) -> Generator[ReqRespPushEmulator[I, O]]:
        topic = self.get_factory().create_topic(req_topic_id)
        subscription = topic.create_subscription()
        emulator = ReqRespPushEmulator(subscription, req_clazz, resp_mapper)
        with emulator.run_push_emulator(self, endpoint_url) as emu:
            yield emu

    @staticmethod
    def read_request_file(file_path: Path) -> dict[str, Any]:
        file_name = file_path.name
        content_type = get_content_type(file_name)
        with open(file_path, "rb") as file:
            file_content = file.read()
        return {"file": (file_name, file_content, content_type)}
