"""Document and investigation endpoints."""

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from txnweave_api.db.database import make_engine
from txnweave_api.db.models import Base

CARD = "6006491234567890123"


def transaction(number="00482913", on="2026-03-14", store="042", register=None, payments=None, **extra):
    return {
        "type": "transaction",
        "transaction_number": number,
        "date": on,
        "time": "18:05",
        "store_number": store,
        "register_number": register,
        "payments": payments if payments is not None else [{"type": "cash", "gift_card_number": None, "amount_cents": 2500}],
        "notes": None,
        **extra,
    }


def gift_card(number=CARD, history=()):
    return {
        "type": "gift_card",
        "gift_card_number": number,
        "history": [
            {"type": "transaction", "transaction_number": "11112222", "date": "2026-05-01", "time": "09:41",
             "store_number": "042", "activation": True},
            *history,
        ],
    }


def online_order(number="88", payments=None, **extra):
    return {
        "type": "online_order",
        "order_number": number,
        "placed_date": "2026-03-10",
        "placed_time": "21:15",
        "customer_city": "Dayton",
        "customer_state": "OH",
        "pickup_store_number": "042",
        "payments": payments if payments is not None else [{"type": "gift_card", "gift_card_number": CARD, "amount_cents": 4999}],
        "notes": None,
        **extra,
    }


def misc(payments=(), **extra):
    return {
        "type": "misc",
        "name": "Suspicious call",
        "date": "2026-03-12",
        "time": "14:00",
        "transaction_number": None,
        "order_number": None,
        "payments": list(payments),
        "notes": None,
        **extra,
    }


def docs_url(investigation_id):
    return f"/api/investigations/{investigation_id}/documents"


# ---- Investigations ----


def test_create_list_rename_and_delete_an_investigation(client):
    created = client.post("/api/investigations", json={"name": "  Case 1  "})
    assert created.status_code == 201
    inv = created.json()
    assert inv["name"] == "Case 1" and inv["document_count"] == 0 and inv["has_unsaved_changes"] is False

    renamed = client.patch(f"/api/investigations/{inv['id']}", json={"name": "   "}).json()
    assert renamed["name"] is None  # blank becomes null
    assert client.patch(f"/api/investigations/{inv['id']}", json={"name": "x" * 201}).status_code == 422

    assert [i["id"] for i in client.get("/api/investigations").json()] == [inv["id"]]
    assert client.delete(f"/api/investigations/{inv['id']}").status_code == 204
    assert client.get(f"/api/investigations/{inv['id']}").status_code == 404


def test_list_is_newest_first(client):
    first = client.post("/api/investigations", json={}).json()["id"]
    second = client.post("/api/investigations", json={}).json()["id"]
    client.post(docs_url(first), json=transaction())  # touches `first`
    assert [i["id"] for i in client.get("/api/investigations").json()] == [first, second]


def test_counts_and_unsaved_changes(client, investigation_id):
    client.post(docs_url(investigation_id), json=gift_card())
    inv = client.get(f"/api/investigations/{investigation_id}").json()
    assert inv["document_count"] == 1
    assert inv["incomplete_count"] == 1  # the activation transaction is missing
    assert inv["has_unsaved_changes"] is True  # never exported


# ---- Create, read, update, delete ----


def test_create_and_get_a_transaction(client, investigation_id):
    response = client.post(docs_url(investigation_id), json=transaction(register="003"))
    assert response.status_code == 201
    doc = response.json()
    assert doc["status"] == "complete"
    assert doc["title"] == "Transaction 00482913 · 03-14-2026 · Store 042 · Reg 003"
    assert doc["payments"] == [{"type": "cash", "gift_card_number": None, "amount_cents": 2500}]
    assert client.get(f"{docs_url(investigation_id)}/{doc['id']}").json()["title"] == doc["title"]


def test_blank_optional_fields_become_null(client, investigation_id):
    doc = client.post(docs_url(investigation_id), json=transaction(register="  ", notes="")).json()
    assert doc["register_number"] is None and doc["notes"] is None


def test_put_replaces_the_document_and_type_cannot_change(client, investigation_id):
    doc = client.post(docs_url(investigation_id), json=transaction()).json()
    url = f"{docs_url(investigation_id)}/{doc['id']}"
    updated = client.put(url, json=transaction(store="051", payments=[
        {"type": "credit_card", "gift_card_number": None, "amount_cents": 100},
        {"type": "other", "gift_card_number": None, "amount_cents": -50},
    ])).json()
    assert updated["store_number"] == "051" and [p["amount_cents"] for p in updated["payments"]] == [100, -50]

    changed_type = client.put(url, json=gift_card())
    assert changed_type.status_code == 422
    assert changed_type.json()["detail"]["code"] == "type_change_not_allowed"


def test_delete_a_document(client, investigation_id):
    doc = client.post(docs_url(investigation_id), json=transaction()).json()
    assert client.delete(f"{docs_url(investigation_id)}/{doc['id']}").status_code == 204
    assert client.get(docs_url(investigation_id)).json() == []


def test_unknown_investigation_or_document_is_404(client, investigation_id):
    assert client.get(docs_url(999)).status_code == 404
    assert client.get(f"{docs_url(investigation_id)}/999").status_code == 404
    assert client.delete(f"{docs_url(investigation_id)}/abc").status_code == 404


# ---- Uniqueness ----


def test_composite_transaction_uniqueness(client, investigation_id):
    url = docs_url(investigation_id)
    first = client.post(url, json=transaction(register="003")).json()

    again = client.post(url, json=transaction(register="003"))
    assert again.status_code == 409
    assert again.json()["detail"] == {
        "code": "duplicate_key",
        "message": "A transaction with this number, date, store and register already exists.",
        "existing_id": first["id"],
    }

    # Changing only the register (or leaving it blank), the store, or the date is accepted.
    assert client.post(url, json=transaction(register="007")).status_code == 201
    assert client.post(url, json=transaction(register=None)).status_code == 201
    assert client.post(url, json=transaction(store="051", register="003")).status_code == 201
    assert client.post(url, json=transaction(on="2026-03-15", register="003")).status_code == 201
    # Two blank registers with the same key clash.
    assert client.post(url, json=transaction(register=None)).status_code == 409


def test_same_key_in_another_investigation_is_fine(client, investigation_id):
    other = client.post("/api/investigations", json={}).json()["id"]
    assert client.post(docs_url(investigation_id), json=transaction()).status_code == 201
    assert client.post(docs_url(other), json=transaction()).status_code == 201


def test_gift_card_numbers_are_unique_and_the_message_hides_the_number(client, investigation_id):
    url = docs_url(investigation_id)
    assert client.post(url, json=gift_card()).status_code == 201
    again = client.post(url, json=gift_card())
    assert again.status_code == 409 and CARD not in again.text


def test_updating_a_document_onto_its_own_key_is_not_a_duplicate(client, investigation_id):
    doc = client.post(docs_url(investigation_id), json=transaction()).json()
    assert client.put(f"{docs_url(investigation_id)}/{doc['id']}", json=transaction(notes="x")).status_code == 200


def test_online_order_end_to_end(client, investigation_id):
    url = docs_url(investigation_id)
    created = client.post(url, json=online_order())
    assert created.status_code == 201
    doc = created.json()
    assert doc["type"] == "online_order" and doc["title"] == "Online Order 88"
    assert doc["customer_state"] == "OH" and doc["payments"][0]["amount_cents"] == 4999
    assert CARD not in doc["title"]

    assert client.get(f"{url}/{doc['id']}").json()["placed_time"] == "21:15"
    updated = client.put(f"{url}/{doc['id']}", json=online_order(customer_city=None, notes="Rush"))
    assert updated.status_code == 200
    assert updated.json()["customer_city"] is None and updated.json()["notes"] == "Rush"


def test_online_order_numbers_are_unique(client, investigation_id):
    url = docs_url(investigation_id)
    first = client.post(url, json=online_order()).json()
    again = client.post(url, json=online_order(placed_date="2026-03-11"))
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "duplicate_key"
    assert again.json()["detail"]["existing_id"] == first["id"]
    assert client.post(url, json=online_order(number="89")).status_code == 201
    assert client.post(url, json=online_order(payments=[])).status_code == 422  # at least 1 payment


def test_misc_accepts_zero_payments_and_repeated_names(client, investigation_id):
    url = docs_url(investigation_id)
    first = client.post(url, json=misc())
    assert first.status_code == 201 and first.json()["payments"] == []
    assert client.post(url, json=misc()).status_code == 201  # names are not unique
    paid = misc(payments=[{"type": "cash", "gift_card_number": None, "amount_cents": -500}], order_number="88")
    assert client.post(url, json=paid).status_code == 201


def test_importance_patch(client, investigation_id):
    url = docs_url(investigation_id)
    paid_by_card = [{"type": "gift_card", "gift_card_number": CARD, "amount_cents": 2500}]
    doc = client.post(url, json=transaction(payments=paid_by_card)).json()  # also makes a card placeholder
    client.get(f"/api/investigations/{investigation_id}/export.csv")  # clears has_unsaved_changes
    assert doc["important"] is False

    patched = client.patch(f"{url}/{doc['id']}", json={"important": True})
    assert patched.status_code == 200 and patched.json()["important"] is True
    assert client.get(f"{url}/{doc['id']}").json()["important"] is True
    assert client.get(f"/api/investigations/{investigation_id}").json()["has_unsaved_changes"] is True

    assert client.patch(f"{url}/{doc['id']}", json={"important": True, "notes": "x"}).status_code == 422
    assert client.patch(f"{url}/{doc['id']}", json={}).status_code == 422
    assert client.patch(f"{url}/999", json={"important": True}).status_code == 404
    gift_card_placeholder = next(d for d in client.get(url).json() if d["status"] == "incomplete")
    response = client.patch(f"{url}/{gift_card_placeholder['id']}", json={"important": True})
    assert response.status_code == 409 and response.json()["detail"]["code"] == "placeholder_not_editable"


# ---- Validation ----


def test_invalid_bodies_are_422_without_echoing_input(client, investigation_id):
    url = docs_url(investigation_id)
    bad_card = transaction(payments=[{"type": "gift_card", "gift_card_number": "12ab" + CARD, "amount_cents": 100}])
    response = client.post(url, json=bad_card)
    assert response.status_code == 422
    assert CARD not in response.text and all("input" not in e for e in response.json()["detail"])

    assert client.post(url, json=transaction(time="24:00")).status_code == 422
    assert client.post(url, json=transaction(on="2026-02-30")).status_code == 422
    assert client.post(url, json=transaction(payments=[])).status_code == 422
    float_amount = transaction(payments=[{"type": "cash", "gift_card_number": None, "amount_cents": 25.5}])
    assert client.post(url, json=float_amount).status_code == 422
    cash_with_card = transaction(payments=[{"type": "cash", "gift_card_number": "123", "amount_cents": 1}])
    assert client.post(url, json=cash_with_card).status_code == 422
    assert client.post(url, json={**transaction(), "surprise": 1}).status_code == 422
    negative_activation = gift_card()
    negative_activation["history"][0]["amount_cents"] = -1
    assert client.post(url, json=negative_activation).status_code == 422


def test_gift_card_history_rules(client, investigation_id):
    url = docs_url(investigation_id)
    order_row = {"type": "online_order", "order_number": "88812345", "date": "2026-03-20", "time": "09:30"}

    def messages(body):
        response = client.post(url, json=body)
        assert response.status_code == 422
        assert CARD not in response.text and "88812345" not in response.text
        return " ".join(e["msg"] for e in response.json()["detail"])

    assert "at least 1 item" in messages({**gift_card(), "history": []})
    no_activation = gift_card()
    no_activation["history"][0]["activation"] = False
    assert "Mark exactly one history row as the activation" in messages(no_activation)
    assert "Mark exactly one" in messages(gift_card(history=[{**order_row, "activation": True}]))
    assert "can have a transaction number" in messages(gift_card(history=[{**order_row, "transaction_number": "1"}]))
    assert "needs an order number" in messages(gift_card(history=[{**order_row, "order_number": None}]))
    old_shape = {**gift_card(), "activation": {"transaction_number": "1", "date": "2026-03-20", "time": "09:30"}}
    assert client.post(url, json=old_shape).status_code == 422  # the activation block no longer exists

    # An order row may be the activation, and may have a store.
    order_activated = {**gift_card(), "history": [{**order_row, "store_number": "017", "activation": True}]}
    saved = client.post(url, json=order_activated)
    assert saved.status_code == 201
    row = saved.json()["history"][0]
    assert (row["type"], row["order_number"], row["transaction_number"], row["store_number"], row["activation"]) == (
        "online_order", "88812345", None, "017", True
    )


# ---- Placeholders through the API ----


def test_list_includes_placeholders_with_referenced_by(client, investigation_id):
    url = docs_url(investigation_id)
    card = client.post(url, json=gift_card(history=[
        {"type": "transaction", "transaction_number": "00482913", "date": "2026-03-14", "time": "18:05", "store_number": "042", "amount_cents": -4000},
    ])).json()

    listed = client.get(url).json()
    placeholders = [d for d in listed if d["status"] == "incomplete"]
    assert sorted(p["title"] for p in placeholders) == [
        "Transaction 00482913 · 03-14-2026 · Store 042",
        "Transaction 11112222 · 05-01-2026 · Store 042",
    ]
    history_ph = next(p for p in placeholders if p["transaction_number"] == "00482913")
    assert history_ph["payments"] == [{"type": "gift_card", "gift_card_number": CARD, "amount_cents": 4000}]
    assert history_ph["referenced_by"] == [{"id": card["id"], "type": "gift_card", "title": "Gift Card …0123", "match": "exact"}]
    assert history_ph["created_at"] is None

    # Filters.
    assert [d["status"] for d in client.get(url, params={"status": "complete"}).json()] == ["complete"]
    assert {d["type"] for d in client.get(url, params={"type": "gift_card"}).json()} == {"gift_card"}

    # Placeholders can be read but not changed or deleted.
    ph_url = f"{url}/{history_ph['id']}"
    assert client.get(ph_url).json()["id"] == history_ph["id"]
    assert client.put(ph_url, json=transaction()).json()["detail"]["code"] == "placeholder_not_editable"
    assert client.delete(ph_url).status_code == 409

    # Saving the real document promotes it: the placeholder disappears.
    real = client.post(url, json=transaction(payments=[{"type": "gift_card", "gift_card_number": CARD, "amount_cents": 4000}])).json()
    ids = [d["id"] for d in client.get(url).json()]
    assert history_ph["id"] not in ids and real["id"] in ids
    assert {r["id"] for r in client.get(f"{url}/{real['id']}").json()["referenced_by"]} == {card["id"]}


def test_list_order_is_type_then_key(client, investigation_id):
    url = docs_url(investigation_id)
    client.post(url, json=gift_card())
    client.post(url, json=transaction(number="2"))
    client.post(url, json=transaction(number="1"))
    titles = [d["title"] for d in client.get(url).json()]
    assert titles == [
        "Transaction 1 · 03-14-2026 · Store 042",
        "Transaction 11112222 · 05-01-2026 · Store 042",  # placeholder, sorted in by key
        "Transaction 2 · 03-14-2026 · Store 042",
        "Gift Card …0123",
    ]


# ---- Database constraints on history rows ----


def test_history_row_checks_hold_in_the_database(tmp_path):
    """The CHECKs stop a bad row even when something writes to the database directly."""
    engine = make_engine(str(tmp_path / "checks.db"))
    Base.metadata.create_all(engine)
    assert not any(c["name"].startswith("activation_") for c in inspect(engine).get_columns("gift_cards"))

    insert = text(
        "INSERT INTO gift_card_history_entries (gift_card_document_id, position, type, transaction_number, order_number,"
        " date, time, store_number, is_activation) VALUES (1, 0, :type, :txn, :order, '2026-03-20', '09:30', :store, :act)"
    )
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO investigations (id, created_at, updated_at) VALUES (1, 'x', 'x')"))
        conn.execute(text("INSERT INTO documents (id, investigation_id, type, created_at, updated_at) VALUES (1, 1, 'gift_card', 'x', 'x')"))
        # An order row with a store is allowed.
        conn.execute(insert, {"type": "online_order", "txn": None, "order": "88812345", "store": "017", "act": 1})

    bad_rows = [
        {"type": "transaction", "txn": None, "order": None, "store": None, "act": 0},  # no transaction number
        {"type": "online_order", "txn": "1", "order": "88812345", "store": None, "act": 0},  # the other type's number
        {"type": "online_order", "txn": None, "order": "88812345", "store": None, "act": 2},  # not 0 or 1
    ]
    for row in bad_rows:
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(insert, row)
    engine.dispose()
