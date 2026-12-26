# Pub/Sub Push Emulators

Test Pub/Sub push delivery to FastAPI endpoints using `ApiTestClient`. Request-response emulation also maps published requests to response payloads before delivery.

## ApiTestClient Helpers

### get_factory()

Returns the `BaseAsyncFactory` stored in `app.state.app_state.factory` or `app.state.app_state.async_factory`, checking `factory` first.

Initialize application state before calling this method, typically by using `ApiTestClient` as a context manager. Raises `ValueError` if neither attribute contains a valid factory.

### run_push_emulator()

Creates a topic subscription and yields a `BasePushEmulator` within a synchronous context manager.

Arguments:

* `endpoint_url` — API endpoint receiving push messages.
* `topic_id` — topic to subscribe to.
* `clazz` — optional Pydantic model for decoding messages.

```python
import time

from pydantic import BaseModel


class Event(BaseModel):
    name: str


topic = client.get_factory().create_topic("events")

with client.run_push_emulator("/pub-sub", "events", Event) as emulator:
    topic.publish(Event(name="created"))

    while not emulator.is_finished(timeout=1):
        time.sleep(0.1)
```

The endpoint must accept a Pub/Sub push request envelope.

### run_req_resp_push_emulator()

Creates a subscription and yields a `ReqRespPushEmulator` within a synchronous context manager.

Arguments:

* `endpoint_url` — API endpoint receiving mapped response payloads.
* `req_topic_id` — request topic to subscribe to.
* `req_clazz` — Pydantic model for decoding requests.
* `resp_mapper` — synchronous callable mapping a request model to a response model.

```python
from pydantic import BaseModel


class JobRequest(BaseModel):
    name: str


class JobResult(BaseModel):
    result: str


topic = client.get_factory().create_topic("job-requests")

with client.run_req_resp_push_emulator(
    "/pub-sub/response",
    "job-requests",
    JobRequest,
    lambda request: JobResult(result=request.name.upper()),
) as emulator:
    topic.publish(JobRequest(name="example"))
    emulator.wait_for(timeout=1, expected_responses=1)

    assert emulator.get_payloads() == [JobRequest(name="example")]
    responses = emulator.get_responses()
    assert len(responses) == 1
    assert responses[0].status_code == 200
```

Mapped payloads are wrapped with `PubsubRequest.create()` and posted to the endpoint. No response topic is created.

## ReqRespPushEmulator

Import directly when managing a subscription yourself:

```python
from ampf.testing.req_resp_push_emulator import ReqRespPushEmulator
```

Constructor arguments: `subscription`, `req_clazz`, and `resp_mapper`.

### Methods

* `run_push_emulator(client, endpoint_url)` — context manager configuring the HTTP client and endpoint.
* `process_message(timeout)` — receives and processes one message; raises `ValueError` if no client has been configured.
* `is_finished(timeout=60.0, expected_responses=1, per_message_timeout=0.1)` — processes one message, then checks the response count or timeout.
* `wait_for(timeout=60.0, expected_responses=1)` — repeatedly processes messages until completion or timeout.
* `get_payloads()` — returns decoded **request** payloads.
* `get_responses()` — returns HTTP responses from endpoint POST requests.

Raw received messages are available in `messages`.

### Processing and Timeout Behavior

Processing is explicit: entering the context manager does not start a background worker. Call `wait_for()`, `is_finished()`, or `process_message()` to deliver messages.

Timeouts are measured from context entry. A timeout is logged and treated as completion; it does **not** raise an exception. Always assert the expected response count and HTTP status codes in tests.
