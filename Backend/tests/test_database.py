"""Regression coverage for the SQLite-backed collection interface."""
import pytest

from app.database import _SqliteStore


@pytest.fixture
def collection(tmp_path):
    store = _SqliteStore(tmp_path / "test.sqlite")
    try:
        yield store.collection("records")
    finally:
        store.conn.close()


def test_collection_crud_and_indexed_queries(collection):
    collection.insert_one({"id": "record-1", "owner": "alice", "value": 1})
    collection.insert_one({"id": "record-2", "owner": "bob", "value": 2})

    assert collection.find_one({"id": "record-1"}) == {
        "id": "record-1",
        "owner": "alice",
        "value": 1,
    }
    assert collection.find({"owner": "bob"}) == [
        {"id": "record-2", "owner": "bob", "value": 2}
    ]
    assert collection.count_documents() == 2

    collection.update_one({"id": "record-1"}, {"$set": {"value": 3}})
    assert collection.find_one({"id": "record-1"})["value"] == 3

    assert collection.delete_one({"id": "record-2"}) == 1
    assert collection.delete_one({"id": "missing"}) == 0
    assert collection.count_documents() == 1


def test_generated_row_key_supports_update_and_delete(collection):
    collection.insert_one({"value": "before"})

    collection.update_one({"value": "before"}, {"$set": {"value": "after"}})
    assert collection.find_one({"value": "after"}) == {"value": "after"}

    assert collection.delete_one({"value": "after"}) == 1


@pytest.mark.parametrize("name", ["records\n", "records; DROP TABLE users", "Records", ""])
def test_collection_rejects_unsafe_names(collection, name):
    with pytest.raises(ValueError, match="unsafe collection name"):
        collection._store.collection(name)
