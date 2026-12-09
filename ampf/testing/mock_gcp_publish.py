from collections.abc import Iterator
from concurrent.futures import Future
from unittest.mock import MagicMock, patch

import pytest
from pydantic import BaseModel


class MockGcpPublish(MagicMock):
    """Mock PublisherClient.publish with assertion helpers."""

    def _get_publish_argument(self, name: str, position: int, index: int) -> object:
        assert 0 <= index < self.call_count, (
            f"No publication found at index {index}. Number of calls: {self.call_count}."
        )
        args, kwargs = self.call_args_list[index]
        if position < len(args):
            return args[position]
        assert name in kwargs, f"Publication at index {index} is missing the {name!r} argument."
        return kwargs[name]

    def assert_topic(self, response_topic: str, index: int = 0) -> None:
        """Assert the topic ID or its full resource path."""
        actual_topic = self._get_publish_argument("topic", 0, index)
        assert isinstance(actual_topic, str), f"Expected a topic of type str, got {type(actual_topic).__name__}."
        # Compare full resource paths exactly.
        # Compare topic IDs against the last path segment.
        topic_to_compare = actual_topic if "/" in response_topic else actual_topic.rsplit("/", 1)[-1]
        assert topic_to_compare == response_topic, f"Expected topic {response_topic!r}, got {actual_topic!r}."

    def get_payload[T: BaseModel](self, clazz: type[T], index: int = 0) -> T:
        """Deserialize the selected publication's payload into a Pydantic model."""
        payload = self._get_publish_argument("data", 1, index)
        assert isinstance(payload, bytes), f"Expected a payload of type bytes, got {type(payload).__name__}."
        return clazz.model_validate_json(payload)


@pytest.fixture
def mock_gcp_publish() -> Iterator[MockGcpPublish]:
    """Mock GCP Pub/Sub publishing with topic and payload helpers."""
    with patch(
        "google.cloud.pubsub_v1.PublisherClient.publish",
        new_callable=MockGcpPublish,
    ) as mock_publish:
        future: Future[str] = Future()
        future.set_result("mock-message-id-123")
        mock_publish.return_value = future

        yield mock_publish
