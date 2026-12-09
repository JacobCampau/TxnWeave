"""CSV Save and Load."""

CARD = "6006491234567890123"
MARKER = "TXNWEAVE_SAVE,format_version,2"
V1_MARKER = "TXNWEAVE_SAVE,format_version,1"  # an older save file, upgraded on load


def transaction(number="00482913", store="042", notes=None, important=False, payments=None):
    return {
        "type": "transaction", "transaction_number": number, "date": "2026-03-14", "time": "18:05",
        "store_number": store, "notes": notes, "important": important,
        "payments": payments or [{"type": "gift_card", "gift_card_number": CARD, "amount_cents": -1250}],
    }


def gift_card(history=()):
    return {
        "type": "gift_card", "gift_card_number": CARD,
        "history": [
            {"type": "transaction", "transaction_number": "11112222", "date": "2026-03-01", "time": "09:41",
             "store_number": "042", "amount_cents": 5000, "activation": True},
            *history,
        ],
    }


def add(client, iid, doc):
    response = client.post(f"/api/investigations/{iid}/documents", json=doc)
    assert response.status_code == 201, response.text


def export(client, iid) -> str:
    response = client.get(f"/api/investigations/{iid}/export.csv")
    assert response.status_code == 200
    return response.content.decode("utf-8")


def load(client, text: str, dry_run: bool, filename="case.csv"):
    return client.post(
        f"/api/investigations/import?dry_run={str(dry_run).lower()}",
        files={"file": (filename, text.encode("utf-8"), "text/csv")},
    )


def minimal_file(*sections: str, marker: str = MARKER) -> str:
    return "\n".join([marker, "investigation_name,Loaded case,exported_at,2026-11-24T15:30:00Z", *sections]) + "\n"


TXN_SECTION = "\nsection,transactions\nref,transaction_number,date,time,store_number,register_number,important,notes\n"
PAY_SECTION = "\nsection,payments\nparent_ref,type,gift_card_number,amount ($)\n"


# ---- Export ----


def test_export_follows_the_layout_and_cell_rules(client, investigation_id):
    add(client, investigation_id, transaction(notes="-not a formula"))
    add(client, investigation_id, gift_card())
    response = client.get(f"/api/investigations/{investigation_id}/export.csv")
    assert response.headers["content-disposition"] == 'attachment; filename="untitled-investigation.csv"'
    text = response.content.decode("utf-8")

    assert text.startswith("﻿" + MARKER)  # BOM, then the marker
    lines = text.lstrip("﻿").splitlines()
    assert lines[1].startswith("investigation_name,,exported_at,")
    assert "T1,00482913,03-14-2026,18:05,042,,false,'-not a formula" in lines  # escaped text
    assert "T1,gift_card,6006491234567890123,-12.50" in lines  # amounts are never escaped
    assert "G1,6006491234567890123,false," in lines
    assert "G1,transaction,11112222,,03-01-2026,09:41,042,50.00,true" in lines  # the activation row
    assert lines[-5:] == [
        "transaction,slate,ellipse", "gift_card,crimson,round-rectangle", "online_order,ink,hexagon",
        "misc,rose,diamond", "important_edge,ink,",
    ]  # settings last


def test_export_clears_unsaved_changes(client, investigation_id):
    add(client, investigation_id, transaction())
    assert client.get(f"/api/investigations/{investigation_id}").json()["has_unsaved_changes"] is True
    export(client, investigation_id)
    assert client.get(f"/api/investigations/{investigation_id}").json()["has_unsaved_changes"] is False


def test_export_of_unknown_investigation_is_404(client):
    assert client.get("/api/investigations/999/export.csv").status_code == 404


# ---- Import ----


def test_round_trip_keeps_documents_importance_and_settings(client, investigation_id):
    iid = investigation_id
    client.patch(f"/api/investigations/{iid}", json={"name": "Store 042 ring"})
    add(client, iid, transaction(important=True, notes="=cmd"))
    add(client, iid, gift_card(history=[{"type": "transaction", "transaction_number": "00482913", "date": "2026-03-14", "time": "18:05", "store_number": "042", "amount_cents": 1250}]))
    styles = client.get(f"/api/investigations/{iid}/settings").json()
    styles["node_styles"]["misc"] = {"color": "slate", "shape": "star"}
    styles["important_edge_color"] = "crimson"
    del styles["is_default"]
    assert client.put(f"/api/investigations/{iid}/settings", json=styles).status_code == 200
    text = export(client, iid)

    dry = load(client, text, dry_run=True)
    assert dry.status_code == 200 and dry.json()["problems"] == []
    assert len(client.get("/api/investigations").json()) == 1  # the dry run wrote nothing

    loaded = load(client, text, dry_run=False)
    assert loaded.status_code == 201
    new = loaded.json()["investigation"]
    assert new["name"] == "Store 042 ring" and new["document_count"] == 2 and new["has_unsaved_changes"] is False

    def strip(doc):
        return {k: v for k, v in doc.items() if k not in {"id", "investigation_id", "created_at", "updated_at", "referenced_by"}}

    before = [strip(d) for d in client.get(f"/api/investigations/{iid}/documents").json()]
    after = [strip(d) for d in client.get(f"/api/investigations/{new['id']}/documents").json()]
    assert after == before  # same fields, signs, notes and important flags
    after_settings = client.get(f"/api/investigations/{new['id']}/settings").json()
    assert after_settings["node_styles"]["misc"] == {"color": "slate", "shape": "star"}
    assert after_settings["important_edge_color"] == "crimson"


def test_round_trip_keeps_online_orders_and_misc(client, investigation_id):
    iid = investigation_id
    add(client, iid, {
        "type": "online_order", "order_number": "88", "placed_date": "2026-03-10", "placed_time": "21:15",
        "customer_city": "Dayton", "customer_state": "OH", "pickup_store_number": "042", "notes": "Rush",
        "payments": [
            {"type": "gift_card", "gift_card_number": CARD, "amount_cents": 4999},
            {"type": "credit_card", "gift_card_number": None, "amount_cents": -100},
        ],
    })
    add(client, iid, {
        "type": "misc", "name": "Suspicious call", "date": "2026-03-12", "time": "14:00",
        "transaction_number": "00482913", "order_number": "88",
        "payments": [{"type": "cash", "gift_card_number": None, "amount_cents": 2000}],
    })
    add(client, iid, {"type": "misc", "name": "Walk-in", "date": "2026-03-13", "time": "08:00", "payments": []})

    loaded = load(client, export(client, iid), dry_run=False)
    assert loaded.status_code == 201 and loaded.json()["report"]["problems"] == []
    new = loaded.json()["investigation"]["id"]

    def strip(doc):
        return {k: v for k, v in doc.items() if k not in {"id", "investigation_id", "created_at", "updated_at", "referenced_by"}}

    before = [strip(d) for d in client.get(f"/api/investigations/{iid}/documents").json()]
    after = [strip(d) for d in client.get(f"/api/investigations/{new}/documents").json()]
    assert after == before  # includes the placeholders the Misc references resolve to


def test_file_without_marker_is_rejected_for_both_modes(client):
    for text in ["", "ref,transaction_number\nT1,123\n", "TXNWEAVE_SAVE,format_version,3\n"]:
        for dry_run in (True, False):
            response = load(client, text, dry_run)
            assert response.status_code == 422
            assert response.json()["detail"]["code"] == "not_a_txnweave_file"
    assert client.get("/api/investigations").json() == []


def test_marker_padded_with_blank_cells_is_accepted(client):
    response = load(client, "TXNWEAVE_SAVE,format_version,1,,,\n", dry_run=True)
    assert response.status_code == 200 and response.json()["counts"]["documents_imported"] == 0


def test_non_utf8_and_oversized_files(client):
    bad = client.post("/api/investigations/import?dry_run=true", files={"file": ("x.csv", b"\xff\xfe\x00bad", "text/csv")})
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "unreadable_file"
    big = minimal_file() + ("x" * 5_000_001)
    assert load(client, big, dry_run=True).status_code == 413


def test_blank_store_skips_the_row_and_its_payments(client):
    text = minimal_file(
        TXN_SECTION + "T1,00482913,03-14-2026,18:05,,,false,\nT2,00482914,03-14-2026,18:06,042,,false,",
        PAY_SECTION + "T1,cash,,5.00\nT2,cash,,-25.50",
    )
    report = load(client, text, dry_run=True).json()
    codes = [(p["section"], p["row"], p["field"], p["code"]) for p in report["problems"]]
    assert ("transactions", 6, "store_number", "missing_required") in codes
    assert ("payments", 11, "parent_ref", "parent_skipped") in codes
    assert report["counts"] == {"rows_read": 4, "documents_imported": 1, "rows_skipped": 2}

    loaded = load(client, text, dry_run=False)
    assert loaded.status_code == 201  # content problems never give an error status
    docs = client.get(f"/api/investigations/{loaded.json()['investigation']['id']}/documents").json()
    assert [d["transaction_number"] for d in docs] == ["00482914"]
    assert docs[0]["payments"][0]["amount_cents"] == -2550  # never flipped


def test_cell_problems_are_reported(client):
    text = minimal_file(
        TXN_SECTION + "T1,00482913,14/03/2026,18:05,042,,false,\nT2,00482913,03-14-2026,18:05,042,,maybe,",
        PAY_SECTION + "T1,cash,,5.00\nT2,cash,,25.505\nT2,cash,,1e3\nT9,cash,,1.00\nT2,cash,,'3.00",
        "\nsection,gift_cards\nref,gift_card_number,activation_transaction_number,activation_date,activation_time,activation_store_number,activation_amount ($),important,notes\n"
        "G1,6.00649E+18,11112222,03-01-2026,09:41,042,-5.00,false,",
        "\nsection,mystery\na,b\n1,2",
        marker=V1_MARKER,
    )
    problems = load(client, text, dry_run=True).json()["problems"]
    found = {(p["field"], p["code"]) for p in problems}
    assert ("date", "invalid_format") in found
    assert ("important", "invalid_format") in found  # a warning: the row is still read
    assert ("amount ($)", "invalid_format") in found  # 25.505 and 1e3
    assert ("parent_ref", "unknown_parent_ref") in found  # T9
    assert any(p["code"] == "unknown_section" and p["section"] == "mystery" for p in problems)
    assert "6006" not in str(problems) and "E+18" not in str(problems)
    # The ' prefix is stripped, so '3.00 is a valid amount for T2.
    assert not any(p["section"] == "payments" and p["row"] == 15 for p in problems)


def test_version_1_negative_activation_is_out_of_range(client):
    text = minimal_file(
        "\nsection,gift_cards\nref,gift_card_number,activation_transaction_number,activation_date,activation_time,activation_store_number,activation_amount ($),important,notes\n"
        "G1,6006491234567890123,11112222,03-01-2026,09:41,042,-5.00,false,",
        marker=V1_MARKER,
    )
    problems = load(client, text, dry_run=True).json()["problems"]
    assert [(p["field"], p["code"]) for p in problems] == [("activation_amount ($)", "out_of_range")]


# ---- Gift Card history rows (format version 2) ----

CARD_SECTION = "\nsection,gift_cards\nref,gift_card_number,important,notes\n"
HISTORY_SECTION = "\nsection,gift_card_history\nparent_ref,type,transaction_number,order_number,date,time,store_number,amount ($),activation\n"


def test_round_trip_keeps_order_history_rows_and_the_activation(client, investigation_id):
    iid = investigation_id
    add(client, iid, {
        "type": "gift_card", "gift_card_number": CARD,
        "history": [
            {"type": "transaction", "transaction_number": "00482913", "date": "2026-03-14", "time": "14:05",
             "store_number": "042", "amount_cents": -3000},
            {"type": "online_order", "order_number": "88812345", "date": "2026-03-20", "time": "09:30",
             "store_number": "017", "amount_cents": 5000, "activation": True},
        ],
    })
    text = export(client, iid)
    assert "G1,online_order,,88812345,03-20-2026,09:30,017,50.00,true" in text.splitlines()

    loaded = load(client, text, dry_run=False).json()
    assert loaded["report"]["format_version"] == 2 and loaded["report"]["problems"] == []
    docs = client.get(f"/api/investigations/{loaded['investigation']['id']}/documents").json()
    card = next(d for d in docs if d["type"] == "gift_card")
    assert [(h["type"], h["activation"]) for h in card["history"]] == [("transaction", False), ("online_order", True)]


def test_card_without_exactly_one_activation_row_is_skipped(client):
    text = minimal_file(
        CARD_SECTION + "G1,6006491234567890123,false,\nG2,6006491234567890456,false,\nG3,6006491234567890789,false,",
        HISTORY_SECTION
        + "G1,transaction,11112222,,03-01-2026,09:41,042,50.00,false\n"
        + "G2,transaction,11112222,,03-01-2026,09:41,042,50.00,true\n"
        + "G2,online_order,,88812345,03-20-2026,09:30,,5.00,yes",
    )
    report = load(client, text, dry_run=True).json()
    activation = {p["row"]: p["message"] for p in report["problems"] if p["code"] == "invalid_activation"}
    assert activation == {
        6: "Gift card …0123 has no history row marked as the activation",
        7: "Gift card …0456 has 2 history rows marked as the activation",
        8: "Gift card …0789 has no history rows",
    }
    assert all(p["field"] == "activation" for p in report["problems"] if p["code"] == "invalid_activation")
    skipped_children = [p for p in report["problems"] if p["code"] == "parent_skipped"]
    assert len(skipped_children) == 3  # every history row of a skipped card
    assert report["counts"]["documents_imported"] == 0
    assert CARD not in str(report)


def test_history_row_cell_rules(client):
    text = minimal_file(
        CARD_SECTION + "G1,6006491234567890123,false,",
        HISTORY_SECTION
        + "G1,transaction,11112222,,03-01-2026,09:41,042,50.00,true\n"
        + "G1,refund,11112222,,03-01-2026,09:41,042,1.00,false\n"  # unknown type
        + "G1,online_order,11112222,88812345,03-20-2026,09:30,,1.00,false\n"  # the other type's number
        + "G1,online_order,,88812345,03-20-2026,09:30,017,-1.00,maybe",  # unreadable flag: read as false
    )
    report = load(client, text, dry_run=True).json()
    found = {(p["row"], p["field"], p["code"], p["severity"]) for p in report["problems"]}
    assert (11, "type", "invalid_format", "error") in found
    assert (12, "transaction_number", "invalid_format", "error") in found
    assert (13, "activation", "invalid_format", "warning") in found
    assert report["counts"]["documents_imported"] == 1  # rows 10 and 13 are enough for the card


def test_version_1_file_is_upgraded_on_load(client):
    text = minimal_file(
        "\nsection,gift_cards\nref,gift_card_number,activation_transaction_number,activation_date,activation_time,activation_store_number,activation_amount ($),important,notes\n"
        "G1,6006491234567890123,11112222,03-01-2026,09:41,042,50.00,true,",
        "\nsection,gift_card_history\nparent_ref,transaction_number,date,time,store_number,amount ($)\n"
        "G1,00482913,03-14-2026,18:05,042,12.50",
        marker=V1_MARKER,
    )
    loaded = load(client, text, dry_run=False).json()
    assert loaded["report"]["format_version"] == 1 and loaded["report"]["problems"] == []
    docs = client.get(f"/api/investigations/{loaded['investigation']['id']}/documents").json()
    card = next(d for d in docs if d["type"] == "gift_card")
    assert card["important"] is True
    assert [(h["type"], h["transaction_number"], h["amount_cents"], h["activation"]) for h in card["history"]] == [
        ("transaction", "11112222", 5000, True),
        ("transaction", "00482913", 1250, False),
    ]
    # The next save is version 2.
    assert export(client, loaded["investigation"]["id"]).lstrip("﻿").startswith(MARKER)


def test_version_1_missing_activation_date_is_reported_on_the_card_row(client):
    text = minimal_file(
        "\nsection,gift_cards\nref,gift_card_number,activation_transaction_number,activation_date,activation_time,activation_store_number,activation_amount ($),important,notes\n"
        "G1,6006491234567890123,11112222,,09:41,042,,false,",
        marker=V1_MARKER,
    )
    problems = load(client, text, dry_run=True).json()["problems"]
    assert [(p["section"], p["field"], p["code"]) for p in problems] == [("gift_cards", "activation_date", "missing_required")]


def test_duplicate_key_keeps_the_first_row(client):
    text = minimal_file(
        TXN_SECTION + "T1,00482913,03-14-2026,18:05,042,,false,\nT2,00482913,03-14-2026,18:20,042,,false,",
        PAY_SECTION + "T1,cash,,5.00\nT2,cash,,6.00",
    )
    problems = load(client, text, dry_run=True).json()["problems"]
    assert [(p["row"], p["code"]) for p in problems] == [(7, "duplicate_key"), (12, "parent_skipped")]
    assert problems[0]["message"].startswith("Duplicate of row 6 (Transaction 00482913")


def test_missing_column_and_settings_problems(client):
    text = minimal_file(
        "\nsection,transactions\nref,transaction_number,date,time,register_number\nT1,00482913,03-14-2026,18:05,",
        PAY_SECTION + "T1,cash,,5.00",
        "\nsection,settings\nsetting,color,shape\nmisc,purple,diamond\ntransaction,slate,ellipse\ntransaction,ink,star",
    )
    problems = load(client, text, dry_run=True).json()["problems"]
    found = [(p["section"], p["field"], p["code"]) for p in problems]
    assert ("transactions", "store_number", "missing_required") in found
    assert [code for section, _, code in found if section == "settings"] == ["invalid_setting", "invalid_setting"]


def test_indistinct_settings_revert_node_styles(client):
    text = minimal_file("\nsection,settings\nsetting,color,shape\nmisc,slate,ellipse\nimportant_edge,crimson,")
    loaded = load(client, text, dry_run=False).json()
    assert [p["code"] for p in loaded["report"]["problems"]] == ["indistinct_styles"]
    settings = client.get(f"/api/investigations/{loaded['investigation']['id']}/settings").json()
    assert settings["node_styles"]["misc"] == {"color": "rose", "shape": "diamond"}
    assert settings["important_edge_color"] == "crimson"


def test_file_without_settings_or_important_imports_with_defaults(client):
    text = minimal_file(
        "\nsection,transactions\nref,transaction_number,date,time,store_number\nT1,00482913,03-14-2026,18:05,042",
        PAY_SECTION + "T1,cash,,5.00",
    )
    loaded = load(client, text, dry_run=False).json()
    assert loaded["report"]["problems"] == [] and loaded["investigation"]["document_count"] == 1
    iid = loaded["investigation"]["id"]
    assert client.get(f"/api/investigations/{iid}/settings").json()["is_default"] is True
    assert client.get(f"/api/investigations/{iid}/documents").json()[0]["important"] is False


def test_missing_file_part_is_422(client):
    assert client.post("/api/investigations/import?dry_run=true").status_code == 422
