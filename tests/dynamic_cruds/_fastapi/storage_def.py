from ampf.base.collection_def import CollectionDef
from ampf.dynamic_cruds.crud_definition import CRUDDefinition

from .author_model import AUTHORS_DEF
from .book_model import BOOKS_DEF

CRUD_DEF: list[CRUDDefinition] = [AUTHORS_DEF, BOOKS_DEF]
STORAGE_DEF: list[CollectionDef] = [CollectionDef(c.key, c.record_class) for c in CRUD_DEF]
