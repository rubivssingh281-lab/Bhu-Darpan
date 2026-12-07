"""Regression coverage for the SQLite-backed collection interface."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event, get_ident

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


def test_sql_keyword_collection_names_are_supported(collection):
    orders = collection._store.collection("order")
    orders.insert_one({"id": "order-1", "owner": "alice"})

    assert orders.find_one({"id": "order-1"}) == {
        "id": "order-1",
        "owner": "alice",
    }
    assert orders.count_documents({"owner": "alice"}) == 1
    assert orders.delete_one({"id": "order-1"}) == 1


def test_count_documents_matches_empty_indexed_and_unindexed_queries(collection):
    collection.insert_one({"id": "record-1", "owner": "alice", "kind": "forecast"})
    collection.insert_one({"id": "record-2", "owner": "alice", "kind": "analysis"})
    collection.insert_one({"id": "record-3", "owner": "bob", "kind": "forecast"})

    assert collection.count_documents() == 3
    assert collection.count_documents({"owner": "alice"}) == 2
    assert collection.count_documents({"kind": "forecast"}) == 2
    assert collection.count_documents({"owner": "alice", "kind": "forecast"}) == 1
    assert collection.count_documents({"kind": "missing"}) == 0


def test_unfiltered_count_does_not_load_document_payloads(collection, monkeypatch):
    collection.insert_one({"id": "record-1"})

    def reject_row_loading(_query):
        raise AssertionError("unfiltered counts should use SQL COUNT")

    monkeypatch.setattr(collection, "_rows", reject_row_loading)

    assert collection.count_documents() == 1


def test_indexed_count_does_not_load_document_payloads(collection, monkeypatch):
    collection.insert_one({
        "id": "record-1",
        "email": "alice@example.test",
        "owner": "alice",
    })

    def reject_row_loading(_query):
        raise AssertionError("indexed counts should use SQL COUNT")

    monkeypatch.setattr(collection, "_rows", reject_row_loading)

    assert collection.count_documents({"id": "record-1"}) == 1
    assert collection.count_documents({"email": "alice@example.test"}) == 1
    assert collection.count_documents({"owner": "alice"}) == 1


def test_count_documents_preserves_null_and_falsy_id_queries(collection):
    collection.insert_one({"id": "record-1", "email": None, "owner": "alice"})
    collection.insert_one({"value": "missing-id"})
    collection.insert_one({"id": "", "email": "empty@example.test"})

    assert collection.find({"email": None}) == [
        {"id": "record-1", "email": None, "owner": "alice"},
        {"value": "missing-id"},
    ]
    assert collection.count_documents({"email": None}) == 2
    assert collection.count_documents({"id": None}) == len(collection.find({"id": None}))
    assert collection.count_documents({"id": ""}) == 1


def test_null_indexed_count_does_not_load_document_payloads(collection, monkeypatch):
    collection.insert_one({"id": "record-null", "email": None, "owner": None})
    collection.insert_one({"id": "record-missing"})
    collection.insert_one({"id": "record-set", "email": "alice@example.test", "owner": "alice"})

    def reject_row_loading(_query):
        raise AssertionError("null indexed counts should use SQL COUNT")

    monkeypatch.setattr(collection, "_rows", reject_row_loading)

    assert collection.count_documents({"email": None}) == 2
    assert collection.count_documents({"owner": None}) == 2


def test_find_matches_null_and_missing_indexed_fields(collection):
    collection.insert_one({"id": "record-null", "email": None, "owner": None})
    collection.insert_one({"id": "record-missing"})
    collection.insert_one({"id": "record-set", "email": "alice@example.test", "owner": "alice"})

    assert {doc["id"] for doc in collection.find({"email": None})} == {
        "record-null",
        "record-missing",
    }
    assert {doc["id"] for doc in collection.find({"owner": None})} == {
        "record-null",
        "record-missing",
    }


def test_generated_row_key_supports_update_and_delete(collection):
    collection.insert_one({"value": "before"})

    collection.update_one({"value": "before"}, {"$set": {"value": "after"}})
    assert collection.find_one({"value": "after"}) == {"value": "after"}

    assert collection.delete_one({"value": "after"}) == 1


def test_update_keeps_primary_key_index_in_sync(collection):
    collection.insert_one({"id": "record-before", "value": 1})

    collection.update_one(
        {"id": "record-before"},
        {"$set": {"id": "record-after", "value": 2}},
    )

    assert collection.find_one({"id": "record-before"}) is None
    assert collection.find_one({"id": "record-after"}) == {
        "id": "record-after",
        "value": 2,
    }


@pytest.mark.parametrize("name", ["records\n", "records; DROP TABLE users", "Records", ""])
def test_collection_rejects_unsafe_names(collection, name):
    with pytest.raises(ValueError, match="unsafe collection name"):
        collection._store.collection(name)


def test_concurrent_collection_access_preserves_records(collection):
    values = range(40)

    def insert(value):
        collection.insert_one({"id": f"record-{value}", "value": value})

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(insert, values))
        records = list(executor.map(
            lambda value: collection.find_one({"id": f"record-{value}"}), values
        ))

    assert [record["value"] for record in records] == list(values)
    assert collection.count_documents() == len(values)


def test_sql_count_waits_for_shared_connection_lock(collection):
    connection_lock = collection._store.lock
    lock_attempted = Event()
    owner_thread = get_ident()

    class ObservedLock:
        def __enter__(self):
            if get_ident() != owner_thread:
                lock_attempted.set()
            return connection_lock.__enter__()

        def __exit__(self, exc_type, exc_value, traceback):
            return connection_lock.__exit__(exc_type, exc_value, traceback)

    def count_records():
        return collection.count_documents()

    collection._store.lock = ObservedLock()
    with ThreadPoolExecutor(max_workers=1) as executor:
        with connection_lock:
            future = executor.submit(count_records)
            assert lock_attempted.wait(timeout=1)
            assert not future.done()

        assert future.result(timeout=1) == 0
