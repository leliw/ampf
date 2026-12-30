# ApiTestClient

`ApiTestClient` extends FastAPI's `TestClient` with status code assertions, conversion from/to Pydantic models, file uploads, and push emulator helpers.

## Setup

```python
import pytest
from fastapi import FastAPI
from pathlib import Path
from pydantic import BaseModel

from ampf.testing.api_test_client import ApiTestClient


class D(BaseModel):
    name: str
    value: str | None = None


@pytest.fixture
def client(app: FastAPI):
    with ApiTestClient(app) as client:
        yield client
```

The examples below assume that the `app` fixture provides the corresponding endpoints.

## Assert status codes

The `get`, `post`, `put`, `patch`, and `delete` methods accept an optional expected status code as the second argument or as `status_code`. They return the original response.

```python
def test_get_status(client: ApiTestClient):
    response = client.get("/", 200)
    assert response.json()["name"] == "foo"

    with pytest.raises(AssertionError):
        client.get("/", 400)
```

If the status code does not match, the assertion message includes the expected and actual status codes and the response body (JSON, or text if it is not valid JSON). Omit `status_code` to skip this assertion.

## Convert responses to Pydantic models

Use `get_typed`, `post_typed`, `put_typed`, or `patch_typed` to validate the JSON response as a Pydantic model. Supply the expected status code and model class as the second and third arguments, or use `status_code` and `ret_clazz`.

```python
def test_get_typed(client: ApiTestClient):
    ret = client.get_typed("/", 200, D)
    assert isinstance(ret, D)
    assert ret.name == "foo"
    assert ret.value == "bar"


def test_post_typed(client: ApiTestClient):
    ret = client.post_typed(
        "/", status_code=200, ret_clazz=D, json=D(name="foo", value="bar")
    )
    assert isinstance(ret, D)
    assert ret.name == "foo"
```

### Lists of models

Use `get_typed_list` or `post_typed_list` for JSON arrays. Each item is validated using the supplied model class. A non-list JSON response raises `TypeError("Response is not a list")`.

```python
def test_get_typed_list(client: ApiTestClient):
    ret = client.get_typed_list("/list", 200, D)
    assert len(ret) == 1
    assert isinstance(ret[0], D)
    assert ret[0].name == "foo"


def test_post_typed_list(client: ApiTestClient):
    ret = client.post_typed_list(
        "/list", status_code=200, ret_clazz=D, json=D(name="foo", value="bar")
    )
    assert len(ret) == 1
    assert isinstance(ret[0], D)


def test_get_typed_list_error(client: ApiTestClient):
    with pytest.raises(TypeError, match="Response is not a list"):
        client.get_typed_list("/", 200, D)
```

## Send Pydantic models

The `post`, `put`, and `patch` methods (including their typed variants) accept a Pydantic model as `json` or `data`. The model is serialized in JSON mode, including only explicitly set fields (`model_fields_set`).

```python
client.post("/", 200, json=D(name="foo", value="bar"))
ret = client.put_typed("/", 200, D, json=D(name="updated", value="bar"))
```

This preserves the distinction between an omitted field and a field explicitly set to `None`, which is useful for partial updates:

```python
class DPatch(BaseModel):
    name: str | None = None
    value: str | None = None


# Sends {"name": "foo"}; value is omitted.
client.patch("/", 200, json=DPatch(name="foo"))

# Sends {"name": "foo", "value": null}.
client.patch("/", 200, json=DPatch(name="foo", value=None))
```

## Upload files

Pass a `Path` as `file` to `post`, `put`, or `patch` to upload a file using the multipart field name `file`. The client reads the file and determines its content type from its name. Use `data` for accompanying form fields.

```python
def test_post_file(client: ApiTestClient, tmp_path: Path):
    file_path = tmp_path / "test_file.txt"
    file_path.write_text("This is a test file.")

    ret = client.post_typed(
        "/file",
        status_code=200,
        ret_clazz=D,
        file=file_path,
        data=D(name="foo", value="bar"),
    )
    assert ret.name == "foo"
    assert ret.value == "bar"
```

`post_typed` and `post_typed_list` expose an optional `file` parameter explicitly. Passing `file=None` skips the upload. You can also use `ApiTestClient.read_request_file(path)` to build a `files` dictionary for a request.

## URL types

All overridden HTTP methods and their typed variants accept a string, an `httpx2.URL`, or a `Path`. Paths are converted to strings before sending the request.

```python
ret = client.get_typed(Path("/topic/message"), 200, D)
assert ret.name == "topic"
assert ret.value == "message"
```

## Factory and push emulators

`get_factory()` returns a `BaseAsyncFactory` from `client.app.state.app_state.factory` or `client.app.state.app_state.async_factory`. The application must initialize this state before using the emulator helpers. If neither attribute contains a `BaseAsyncFactory`, the method raises `ValueError`.

### Push emulator

`run_push_emulator(endpoint_url, topic_id, clazz=None)` creates a subscription for the topic and runs a `BasePushEmulator` in a context manager. The optional `clazz` specifies the message model.

```python
with client.run_push_emulator("/push", "messages", D) as emulator:
    # Exercise application code that publishes messages to this topic.
    ...
```

### Request/response push emulator

`run_req_resp_push_emulator(endpoint_url, req_topic_id, req_clazz, resp_mapper)` creates a subscription for the request topic and runs a `ReqRespPushEmulator` in a context manager. Supply the request model class and a callable mapping request models to response models.

```python
class Request(BaseModel):
    name: str


def map_response(request: Request) -> D:
    return D(name=request.name, value="processed")


with client.run_req_resp_push_emulator(
    "/push", "requests", Request, map_response
) as emulator:
    # Exercise application code that sends requests to this topic.
    ...
```
