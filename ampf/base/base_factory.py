import logging
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from types import UnionType
from typing import Annotated, Any, Union, get_args, get_origin
from warnings import deprecated

from pydantic import BaseModel

from ampf.base.base_topic import BaseTopic
from ampf.base.collection_def import CollectionDef
from ampf.base.exceptions import KeyNotExistsException

from .base_blob_storage import BaseBlobStorage
from .base_collection_storage import BaseCollectionStorage
from .base_query_storage import BaseQueryStorage
from .blob_model import BaseBlobMetadata, Blob, BlobLocation

_log = logging.getLogger(__name__)


class BaseFactory(ABC):
    """Factory creating objects"""

    def __init__(self, collection_defs: list[CollectionDef[Any]] | None = None):
        self._collection_defs: dict[str, CollectionDef] = {}
        self._type_to_collection_defs: dict[type[BaseModel], CollectionDef] = {}
        if collection_defs:
            self.register_collections(collection_defs)

    @abstractmethod
    def create_storage[T: BaseModel](
        self,
        collection_name: str,
        clazz: type[T],
        key: str | Callable[[T], str] | None = None,
    ) -> BaseQueryStorage[T]:
        """Creates standard key-value storage for items of given class.

        Args:
            collection_name: name of collection where items are stored
            clazz: class of items
            key: name of item's property which is used as a key or a function to extract key

        Returns:
            Storage object.
        """

    def create_compact_storage[T: BaseModel](
        self,
        collection_name: str,
        clazz: type[T],
        key: str | Callable[[T], str] | None = None,
    ) -> BaseQueryStorage[T]:
        """Creates _compact_ key-value storage for items of given class.

        It should be used for smaller collections.
        It creates standard storage by default.

        Args:
            collection_name: name of collection where items are stored
            clazz: class of items
            key: name of item's property which is used as a key or a function to extract key

        Returns:
            Storage object.
        """
        return self.create_storage(collection_name, clazz, key)

    @abstractmethod
    def create_blob_storage[T: BaseBlobMetadata](
        self,
        collection_name: str | None = None,
        clazz: type[T] | None = None,
        content_type: str | None = None,
        bucket_name: str | None = None,
    ) -> BaseBlobStorage[T]:
        """Creates blob storage for items of given class.

        Args:
            collection_name: name of the collection where blobs are stored
            clazz: class of metadata
            content_type: content type of blobs
            bucket_name: name of the bucket where blobs are stored
        Returns:
            Blob storage object.
        """

    def create_collection[T: BaseModel](self, definition: CollectionDef[T] | dict) -> BaseCollectionStorage[T]:
        """Creates collection from its definition. Definition can contain also subcollections definitions.

        Args:
            definition: Collection definition
        Returns:
            Collection object.
        """
        if isinstance(definition, dict):
            definition = CollectionDef(**definition)
        return BaseCollectionStorage(self.create_storage, definition)  # pyright: ignore[reportAbstractUsage]

    def create_storage_tree[T: BaseModel](self, root: CollectionDef[T]) -> BaseCollectionStorage[T]:
        """Creates storage tree from its definition.

        Args:
            root: Collection definition
        Returns:
            Collection object.
        """
        return self.create_collection(root)

    def register_collections(self, definitions: list[CollectionDef[Any]]) -> None:
        """Register collection definitions and storage providers for their models."""
        model_classes: list[type[BaseModel]] = []

        for definition in definitions:
            self._collection_defs[definition.collection_name] = definition

            if definition.clazz is None:
                continue

            for model_class in iter_model_classes(definition.clazz):
                self._type_to_collection_defs[model_class] = definition
                model_classes.append(model_class)

        try:
            from ampf.dependency.dependency_registry import DependencyRegistry
        except ImportError:
            return

        def register_storage(model_class: type[BaseModel]) -> None:
            @DependencyRegistry.register_for_type(BaseCollectionStorage[model_class])
            def get_collection():
                return self.get_collection(model_class)

        for model_class in model_classes:
            register_storage(model_class)

    def get_collection[T: BaseModel](self, collection_name_or_type: str | type[T] | Any) -> BaseCollectionStorage[T]:
        """Retrieves a collection by its name or type from the registered definitions.

        Args:
            collection_name_or_type: The name or type of the collection.
        Returns:
            The collection object.
        """
        if isinstance(collection_name_or_type, str):
            if collection_name_or_type not in self._collection_defs:
                raise KeyNotExistsException(f"Collection {collection_name_or_type} not registered")
            definition = self._collection_defs[collection_name_or_type]
        else:
            if collection_name_or_type not in self._type_to_collection_defs:
                raise KeyNotExistsException(f"Collection for type {collection_name_or_type.__name__} not registered")
            definition = self._type_to_collection_defs[collection_name_or_type]
        return self.create_collection(definition)

    def drop_all(self) -> None:
        """Deletes data from all registered collections.

        Only collections registered with this factory are affected.
        It's useful in tests.
        """
        for c in self._collection_defs.values():
            self.create_collection(c).drop()

    def create_blob_location(self, name: str, bucket: str | None = None) -> BlobLocation:
        """Creates a BlobLocation object.

        Args:
            name: The name of the blob.
            bucket: The name of the bucket.
        Returns:
            The created BlobLocation object.
        """
        return BlobLocation(name=name, bucket=bucket)

    @deprecated("Use download() method instead")
    def download_blob(self, blob_location: BlobLocation) -> Blob:
        """Downloads a blob from the specified file location.

        Args:
            blob_location: The location of the file to load.

        Returns:
            Blob: The loaded blob.
        """
        try:
            bs = self.create_blob_storage("", bucket_name=blob_location.bucket)
            return bs.download(blob_location.name)
        except KeyNotExistsException:
            _log.warning("Error downloading blob: %s", blob_location.name)
            raise

    @deprecated("Use upload() method instead")
    def upload_blob(self, blob_location: BlobLocation, blob: Blob) -> None:
        """Uploads a blob to the specified file location.

        Args:
            blob_location: The location to save the blob.
            blob: The blob to save.
        """
        bs = self.create_blob_storage("", bucket_name=blob_location.bucket)
        bs.upload(blob)

    def delete_blob(
        self, blob_location: BlobLocation | None = None, bucket_name: str | None = None, blob_name: str | None = None
    ) -> None:
        """Deletes a blob from the specified file location.

        Args:
            blob_location: The location of the file to delete.
            bucket_name: The name of the bucket to delete the blob from.
            blob_name: The name of the blob to delete.
        """
        if blob_location and bucket_name:
            raise ValueError("Cannot specify both blob_location and bucket_name")
        if blob_location:
            bucket_name = blob_location.bucket
        if blob_location and blob_name:
            raise ValueError("Cannot specify both blob_location and blob_name")
        if blob_location:
            blob_name = blob_location.name
        if not blob_name:
            raise ValueError("Blob name must be specified either in blob_location or as blob_name")
        bs = self.create_blob_storage("", bucket_name=bucket_name)
        bs.delete(blob_name)

    def upload(self, blob: Blob, blob_location: BlobLocation | None = None, bucket_name: str | None = None) -> None:
        """Uploads a blob to the specified file location.

        Args:
            blob: The blob to save.
            blob_location: The location to save the blob.
            bucket_name: The name of the bucket to save the blob.
        """
        if blob_location and bucket_name:
            raise ValueError("Cannot specify both blob_location and bucket_name")
        if blob_location:
            bucket_name = blob_location.bucket
            blob_name = blob_location.name
        else:
            blob_name = None
        bs = self.create_blob_storage("", bucket_name=bucket_name)
        if blob_name:
            blob = Blob(name=blob_name, content=blob.content, metadata=blob.metadata, content_type=blob.content_type)
        bs.upload(blob)

    def download(
        self, blob_location: BlobLocation | None = None, bucket_name: str | None = None, blob_name: str | None = None
    ) -> Blob:
        """Downloads a blob from the specified file location.

        Args:
            blob_location: The location of the file to load.
            bucket_name: The name of the bucket to load the blob from.
            blob_name: The name of the blob to load.
        Returns:
            Blob: The loaded blob.
        """
        if blob_location and bucket_name:
            raise ValueError("Cannot specify both blob_location and bucket_name")
        if blob_location:
            bucket_name = blob_location.bucket
        if blob_location and blob_name:
            raise ValueError("Cannot specify both blob_location and blob_name")
        if blob_location:
            blob_name = blob_location.name
        if not blob_name:
            raise ValueError("Blob name must be specified either in blob_location or as blob_name")
        try:
            bs = self.create_blob_storage("", bucket_name=bucket_name)
            return bs.download(blob_name)
        except KeyNotExistsException:
            _log.warning("Error downloading blob: %s", blob_name)
            raise

    def create_topic(self, topic_id: str) -> BaseTopic[BaseModel]:
        """Creates a topic (a sender object to publish messages to)

        Args:
            topic_id: The ID of the topic.
        Returns:
            The created BaseTopic object.
        """
        raise NotImplementedError(f"create_topic() method is not implemented in {self.__class__.__name__}")


def iter_model_classes(annotation: Any) -> Iterator[type[BaseModel]]:
    """Yield Pydantic model classes from an annotated type or a union."""
    origin = get_origin(annotation)

    if origin is Annotated:
        yield annotation
        wrapped_type, *_metadata = get_args(annotation)
        yield from iter_model_classes(wrapped_type)
        return

    if origin in (UnionType, Union):
        for member in get_args(annotation):
            yield from iter_model_classes(member)
        return

    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        yield annotation
        return

    raise TypeError(f"Expected a Pydantic model type, got {annotation!r}")
