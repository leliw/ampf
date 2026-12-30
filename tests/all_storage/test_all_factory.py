import pytest
from pydantic import BaseModel

from ampf.base.base_collection_storage import BaseCollectionStorage
from ampf.base.base_factory import BaseFactory
from ampf.base.blob_model import Blob, BlobLocation
from ampf.base.collection_def import CollectionDef
from ampf.base.exceptions import KeyNotExistsException
from ampf.dependency.dependency_registry import DependencyRegistry
from ampf.gcp import GcpFactory
from ampf.in_memory import InMemoryFactory
from ampf.local import LocalFactory


@pytest.fixture(params=[InMemoryFactory, LocalFactory, GcpFactory])
def factory(gcp_factory, request, tmp_path):
    if request.param == LocalFactory:
        factory = request.param(tmp_path)
    elif request.param == GcpFactory:
        factory = gcp_factory
    else:
        factory = request.param()
    return factory


class T(BaseModel):
    name: str


def test_create_storage(factory):
    storage = factory.create_storage("test", T, "name")

    assert storage is not None


def test_create_compact_storage(factory):
    storage = factory.create_compact_storage("test", T, "name")

    assert storage is not None


def test_create_blob_storage(factory):
    storage = factory.create_blob_storage("test", T)

    assert storage is not None


def test_upload_and_download_blob_old(factory):
    # Given: A blob and a blob location
    blob_location = BlobLocation(name="blob_test.txt")
    blob = Blob(name="blob_test.txt", content=b"test data")
    # When: A blob is uploaded
    factory.upload_blob(blob_location, blob)
    # Then: It can be downloaded
    blob = factory.download_blob(blob_location)
    assert blob.content == b"test data"


def test_create_blob_location(factory: BaseFactory):
    location = factory.create_blob_location("test/location")

    assert location is not None
    assert location.name == "test/location"


class D(BaseModel):
    name: str
    value: str


def test_register_and_get_collection(factory: BaseFactory):
    # Given: A collection definition
    storage_def = CollectionDef("my_collection", D, "name")

    # When: The collection is registered
    factory.register_collections([storage_def])

    # Then: The collection can be retrieved by name
    storage = factory.get_collection("my_collection")
    assert storage is not None
    assert storage.decorated.collection_name == "my_collection"

    # And: The collection can be retrieved by type
    storage_by_type = factory.get_collection(D)
    assert storage_by_type is not None
    assert storage_by_type.decorated.collection_name == "my_collection"

    # And: The collection can be retrieved by DependencyRegistry 
    storage_by_dr = DependencyRegistry.get(BaseCollectionStorage[D])
    assert storage_by_dr is not None
    assert storage_by_dr.decorated.collection_name == "my_collection"
    
    # And: Saving data works
    storage.save(D(name="test", value="val"))
    assert storage.get("test").value == "val"

    # And: Getting an unregistered collection raises an exception
    with pytest.raises(KeyNotExistsException):
        factory.get_collection("non_existent")

    # And: Getting an unregistered type raises an exception
    class UnregisteredModel(BaseModel):
        pass

    with pytest.raises(KeyNotExistsException):
        factory.get_collection(UnregisteredModel)

@pytest.fixture(params=[InMemoryFactory, LocalFactory, GcpFactory])
def factory_with_collections(gcp_factory, request, tmp_path):
    storage_def = CollectionDef("my_collection", D, "name")
    if request.param == LocalFactory:
        factory = request.param(tmp_path, collection_defs=[storage_def])
    else:
        factory = request.param(collection_defs=[storage_def])
    return factory

def test_register_in_constructor_and_get_collection(factory_with_collections: BaseFactory):
    # When: A factory is created with collection definitions
    factory = factory_with_collections


    # Then: The collection can be retrieved by name
    storage = factory.get_collection("my_collection")
    assert storage is not None
    assert storage.decorated.collection_name == "my_collection"

    # And: The collection can be retrieved by type
    storage_by_type = factory.get_collection(D)
    assert storage_by_type is not None
    assert storage_by_type.decorated.collection_name == "my_collection"

    # And: The collection can be retrieved by DependencyRegistry 
    storage_by_dr = DependencyRegistry.get(BaseCollectionStorage[D])
    assert storage_by_dr is not None
    assert storage_by_dr.decorated.collection_name == "my_collection"
    
    # And: Saving data works
    storage.save(D(name="test", value="val"))
    assert storage.get("test").value == "val"

    # And: Getting an unregistered collection raises an exception
    with pytest.raises(KeyNotExistsException):
        factory.get_collection("non_existent")

    # And: Getting an unregistered type raises an exception
    class UnregisteredModel(BaseModel):
        pass

    with pytest.raises(KeyNotExistsException):
        factory.get_collection(UnregisteredModel)

def test_upload_and_delete_blob_old(factory: BaseFactory):
    # Given: An uploaded blob and a blob location
    blob_location = BlobLocation(name="blob_test.txt")
    blob = Blob(name="blob_test.txt", content=b"test data")
    factory.upload_blob(blob_location, blob)
    # When: A blob is deleted
    factory.delete_blob(blob_location)
    # Then: It can't be downloaded
    with pytest.raises(KeyNotExistsException):
        factory.download_blob(blob_location)

def test_upload_and_download_blob(factory: BaseFactory):
    # Given: An uploaded blob and a blob location
    blob_location = BlobLocation(name="blob_test.txt")
    blob = Blob(name="blob_test.txt", content=b"test data")
    factory.upload(blob)
    # When: A blob is downloaded
    downloaded_blob = factory.download(blob_location)
    # Then: The content is correct
    assert downloaded_blob.content == b"test data"

def test_upload_and_delete_blob(factory: BaseFactory):
    # Given: An uploaded blob and a blob location
    blob_location = BlobLocation(name="blob_test.txt")
    blob = Blob(name="blob_test.txt", content=b"test data")
    factory.upload(blob)
    # When: A blob is deleted
    factory.delete_blob(blob_location)
    # Then: It can't be downloaded
    with pytest.raises(KeyNotExistsException):
        factory.download(blob_location)
