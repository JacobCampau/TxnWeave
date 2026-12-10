"""Saved node positions."""

CARD = "6006491234567890123"


def gift_card(history=()):
    return {
        "type": "gift_card",
        "gift_card_number": CARD,
        "history": [
            {"type": "transaction", "transaction_number": "11112222", "date": "2026-05-01", "time": "09:41",
             "store_number": "042", "activation": True},
            *history,
        ],
    }


def transaction(number="11112222", on="2026-05-01", store="042", card_payment=True):
    payment = (
        {"type": "gift_card", "gift_card_number": CARD, "amount_cents": 2500}
        if card_payment
        else {"type": "cash", "gift_card_number": None, "amount_cents": 2500}
    )
    return {
        "type": "transaction", "transaction_number": number, "date": on, "time": "18:05",
        "store_number": store, "payments": [payment],
    }


def url(iid, path=""):
    return f"/api/investigations/{iid}{path}"


def graph_positions(client, iid) -> dict:
    nodes = client.get(url(iid, "/graph")).json()["elements"]["nodes"]
    return {node["data"]["id"]: node.get("position") for node in nodes}


def placeholder_id(client, iid, doc_type) -> str:
    docs = client.get(url(iid, "/documents")).json()
    return next(d["id"] for d in docs if d["status"] == "incomplete" and d["type"] == doc_type)


def test_patch_then_graph_returns_the_positions(client, investigation_id):
    iid = investigation_id
    card = client.post(url(iid, "/documents"), json=gift_card()).json()
    txn_ph = placeholder_id(client, iid, "transaction")
    body = {"positions": {card["id"]: {"x": 140.5, "y": -32.0}, txn_ph: {"x": 260.0, "y": 18.25}}}
    assert client.patch(url(iid, "/layout"), json=body).status_code == 204

    positions = graph_positions(client, iid)
    assert positions == {card["id"]: {"x": 140.5, "y": -32.0}, txn_ph: {"x": 260.0, "y": 18.25}}

    # A node with no saved spot has no `position` key at all.
    client.post(url(iid, "/documents"), json=transaction(number="99", card_payment=False))
    nodes = client.get(url(iid, "/graph")).json()["elements"]["nodes"]
    assert any("position" not in node for node in nodes)


def test_put_replaces_everything(client, investigation_id):
    iid = investigation_id
    two = {"positions": {"1": {"x": 0, "y": 0}, "2": {"x": 1, "y": 1}}}
    assert client.patch(url(iid, "/layout"), json=two).status_code == 204
    assert client.put(url(iid, "/layout"), json={"positions": {"3": {"x": 5, "y": 5}}}).status_code == 204
    card = client.post(url(iid, "/documents"), json=gift_card()).json()  # document 1 exists now
    assert graph_positions(client, iid)[card["id"]] is None  # its old row was dropped by the PUT
    assert client.put(url(iid, "/layout"), json={"positions": {}}).status_code == 204


def test_invalid_bodies_and_unknown_investigation(client, investigation_id):
    layout = url(investigation_id, "/layout")
    bad_bodies = [
        '{"positions": {"1": {"x": NaN, "y": 0}}}',
        '{"positions": {"1": {"x": 1000001, "y": 0}}}',
        '{"positions": {"ph-misc-5f4bd08dab58": {"x": 0, "y": 0}}}',
        # A 20-digit card number. Note: NODE_ID_PATTERN allows up to 19 digits, so a 16-19 digit
        # card number would pass; that conflict is flagged for the design docs.
        '{"positions": {"' + CARD + '0": {"x": 0, "y": 0}}}',
        '{"positions": {}, "extra": 1}',
        '{"positions": {"1": {"x": 0, "y": 0, "z": 0}}}',
    ]
    for body in bad_bodies:
        response = client.patch(layout, content=body, headers={"content-type": "application/json"})
        assert response.status_code == 422, body
        assert CARD not in response.text
    too_many = {"positions": {str(i): {"x": 0, "y": 0} for i in range(1, 5002)}}
    assert client.put(layout, json=too_many).status_code == 422
    assert client.put(url(999, "/layout"), json={"positions": {}}).status_code == 404
    assert client.patch(url(999, "/layout"), json={"positions": {}}).status_code == 404


def test_positions_are_not_an_unsaved_change(client, investigation_id):
    iid = investigation_id
    client.post(url(iid, "/documents"), json=gift_card())
    client.get(url(iid, "/export.csv"))
    before = client.get(url(iid)).json()
    client.patch(url(iid, "/layout"), json={"positions": {"1": {"x": 3, "y": 4}}})
    client.put(url(iid, "/layout"), json={"positions": {"1": {"x": 5, "y": 6}}})
    after = client.get(url(iid)).json()
    assert after["updated_at"] == before["updated_at"] and after["has_unsaved_changes"] is False


def test_deleting_a_document_or_investigation_removes_rows(client, investigation_id):
    iid = investigation_id
    card = client.post(url(iid, "/documents"), json=gift_card()).json()
    client.patch(url(iid, "/layout"), json={"positions": {card["id"]: {"x": 1, "y": 2}}})
    assert client.delete(url(iid, f"/documents/{card['id']}")).status_code == 204
    again = client.post(url(iid, "/documents"), json=gift_card()).json()
    client.patch(url(iid, "/layout"), json={"positions": {card["id"]: {"x": 1, "y": 2}, again["id"]: {"x": 7, "y": 8}}})
    assert graph_positions(client, iid)[again["id"]] == {"x": 7, "y": 8}

    # The deleted document's row is gone: if ID reuse ever happened, it couldn't inherit it.
    from txnweave_api.db import models  # read the table directly
    from txnweave_api.db.database import get_session
    from txnweave_api.main import app

    session = next(app.dependency_overrides[get_session]())
    assert client.delete(url(iid)).status_code == 204
    assert session.query(models.NodePosition).count() == 0  # cascade


def test_promoted_gift_card_takes_the_placeholder_position(client, investigation_id):
    iid = investigation_id
    client.post(url(iid, "/documents"), json=transaction())  # pays with CARD: a Gift Card placeholder
    card_ph = placeholder_id(client, iid, "gift_card")
    client.patch(url(iid, "/layout"), json={"positions": {card_ph: {"x": 42, "y": -7}}})

    card = client.post(url(iid, "/documents"), json=gift_card()).json()
    positions = graph_positions(client, iid)
    assert positions[card["id"]] == {"x": 42, "y": -7}
    assert card_ph not in positions


def test_unknown_store_transaction_placeholder_is_inherited(client, investigation_id):
    iid = investigation_id
    history = [{"type": "transaction", "transaction_number": "777", "date": "2026-05-02", "time": "10:00", "store_number": None, "amount_cents": -500}]
    client.post(url(iid, "/documents"), json=gift_card(history=history))
    docs = client.get(url(iid, "/documents")).json()
    ph = next(d["id"] for d in docs if d["status"] == "incomplete" and d.get("transaction_number") == "777")
    client.patch(url(iid, "/layout"), json={"positions": {ph: {"x": 9, "y": 9}}})

    txn = client.post(url(iid, "/documents"), json=transaction(number="777", on="2026-05-02")).json()
    assert graph_positions(client, iid)[txn["id"]] == {"x": 9, "y": 9}


def test_put_that_promotes_keeps_the_documents_own_position(client, investigation_id):
    iid = investigation_id
    txn = client.post(url(iid, "/documents"), json=transaction(card_payment=False)).json()
    client.post(url(iid, "/documents"), json={**transaction(number="555", card_payment=True)})
    card_ph = placeholder_id(client, iid, "gift_card")
    card = client.post(url(iid, "/documents"), json={**gift_card(), "gift_card_number": "1111"}).json()
    body = {"positions": {card["id"]: {"x": 1, "y": 1}, card_ph: {"x": 50, "y": 50}, txn["id"]: {"x": 0, "y": 0}}}
    client.patch(url(iid, "/layout"), json=body)

    # Changing the card's number to CARD promotes the placeholder, but the card was already placed.
    assert client.put(url(iid, f"/documents/{card['id']}"), json=gift_card()).status_code == 200
    assert graph_positions(client, iid)[card["id"]] == {"x": 1, "y": 1}


def test_export_then_import_has_no_positions(client, investigation_id):
    iid = investigation_id
    card = client.post(url(iid, "/documents"), json=gift_card()).json()
    client.patch(url(iid, "/layout"), json={"positions": {card["id"]: {"x": 1, "y": 2}}})
    text = client.get(url(iid, "/export.csv")).content
    loaded = client.post(
        "/api/investigations/import?dry_run=false", files={"file": ("case.csv", text, "text/csv")}
    ).json()["investigation"]
    assert all(position is None for position in graph_positions(client, loaded["id"]).values())
