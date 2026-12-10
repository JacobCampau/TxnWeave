"""Relationship resolution. Pure: no database."""

from datetime import date

import pytest

from txnweave_api.schemas.documents import (
    GiftCardHistoryEntryOut,
    GiftCardOut,
    MiscOut,
    OnlineOrderOut,
    PaymentOut,
    TransactionOut,
)
from txnweave_api.services.relationship_service import resolve
from txnweave_api.services.titles import gift_card_title, transaction_title

IID = 1
CARD = "6006491234567890123"
MAR14 = date(2026, 3, 14)
APR02 = date(2026, 4, 2)
MAY01 = date(2026, 5, 1)
MAR20 = date(2026, 3, 20)


class Docs:
    """Builds saved documents with increasing IDs."""

    def __init__(self):
        self.next_id = 1

    def _id(self) -> str:
        doc_id = str(self.next_id)
        self.next_id += 1
        return doc_id

    def txn(self, number, on, store, register=None, payments=None):
        return TransactionOut(
            id=self._id(), investigation_id=IID, status="complete", type="transaction",
            title=transaction_title(number, on, store, register),
            transaction_number=number, date=on, time="10:00", store_number=store, register_number=register,
            payments=payments or [PaymentOut(type="cash", amount_cents=100)],
        )

    def card(self, number, act_number=None, act_date=MAR14, act_store=None, history=(), act_order=None):
        """A saved card. Its activation is history row 0: transaction `act_number`, or online
        order `act_order` when given. `history` holds the other rows."""
        if act_order is not None:
            activation = GiftCardHistoryEntryOut(
                type="online_order", order_number=act_order, date=act_date, time="08:00",
                store_number=act_store, activation=True,
            )
        else:
            activation = GiftCardHistoryEntryOut(
                type="transaction", transaction_number=act_number, date=act_date, time="08:00",
                store_number=act_store, activation=True,
            )
        return GiftCardOut(
            id=self._id(), investigation_id=IID, status="complete", type="gift_card",
            title=gift_card_title(number), gift_card_number=number,
            history=[activation, *history],
        )

    def misc(self, txn_number=None, order_number=None, payments=()):
        name = f"Misc {self.next_id}"
        return MiscOut(
            id=self._id(), investigation_id=IID, status="complete", type="misc", title=name, name=name,
            date=date(2026, 1, 1), time="09:00", transaction_number=txn_number, order_number=order_number,
            payments=list(payments),
        )

    def order(self, number, payments, pickup=None):
        return OnlineOrderOut(
            id=self._id(), investigation_id=IID, status="complete", type="online_order",
            title=f"Online Order {number}", order_number=number,
            placed_date=date(2026, 1, 1), placed_time="10:00", pickup_store_number=pickup, payments=payments,
        )


def history(number, on, store=None, amount=None):
    """A transaction history row, not the activation."""
    return GiftCardHistoryEntryOut(
        type="transaction", transaction_number=number, date=on, time="12:00", store_number=store, amount_cents=amount
    )


def order_history(number, on, store=None, amount=None, time="09:30"):
    """An online order history row, not the activation."""
    return GiftCardHistoryEntryOut(
        type="online_order", order_number=number, date=on, time=time, store_number=store, amount_cents=amount
    )


def link_kinds(resolution, source_id, target_id):
    return {(link.kind, link.ref, link.match) for link in resolution.links if (link.source_id, link.target_id) == (source_id, target_id)}


def card_payment(amount, number=CARD):
    return PaymentOut(type="gift_card", gift_card_number=number, amount_cents=amount)


def refs(resolution, target_id):
    return {(ref.id, ref.match) for ref in resolution.referenced_by.get(target_id, [])}


# ---- Matching table ----


@pytest.fixture
def table():
    d = Docs()
    saved = {
        "A": d.txn("00482913", MAR14, "042", "003"),
        "B": d.txn("00482913", MAR14, "042", "007"),
        "C": d.txn("00482913", MAR14, "051"),
        "D": d.txn("00482913", APR02, "042"),
    }
    return d, saved


def test_activation_with_number_date_store_links_exactly(table):
    d, s = table
    card = d.card("111", "00482913", APR02, "042")
    r = resolve(IID, [*s.values(), card])
    assert refs(r, s["D"].id) == {(card.id, "exact")}


def test_history_with_store_051_links_exactly_to_c(table):
    d, s = table
    card = d.card("222", "9", MAR14, history=[history("00482913", MAR14, "051")])
    r = resolve(IID, [*s.values(), card])
    assert (card.id, "exact") in refs(r, s["C"].id)


def test_store_042_is_ambiguous_between_a_and_b(table):
    d, s = table
    card = d.card("333", "00482913", MAR14, "042")
    r = resolve(IID, [*s.values(), card])
    assert refs(r, s["A"].id) == refs(r, s["B"].id) == {(card.id, "ambiguous")}
    assert refs(r, s["C"].id) == set()


def test_no_store_is_ambiguous_between_a_b_and_c(table):
    d, s = table
    card = d.card("444", "00482913", MAR14)
    r = resolve(IID, [*s.values(), card])
    for key in "ABC":
        assert refs(r, s[key].id) == {(card.id, "ambiguous")}


def test_misc_number_only_is_ambiguous_with_all_four(table):
    d, s = table
    misc = d.misc("00482913")
    r = resolve(IID, [*s.values(), misc])
    for key in "ABCD":
        assert refs(r, s[key].id) == {(misc.id, "ambiguous")}


def test_unmatched_references_make_placeholders(table):
    d, s = table
    card = d.card("555", "00482913", MAY01, "042")
    misc = d.misc("11112222")
    r = resolve(IID, [*s.values(), card, misc])
    titles = sorted(p.title for p in r.placeholders)
    assert titles == ["Transaction 00482913 · 05-01-2026 · Store 042", "Transaction 11112222"]


# ---- Placeholders, promotion ----


def test_activation_and_misc_share_one_placeholder():
    d = Docs()
    card = d.card(CARD, "11112222", MAY01, "042")
    misc = d.misc("11112222")
    r = resolve(IID, [card, misc])
    assert len(r.placeholders) == 1
    ph = r.placeholders[0]
    assert (ph.transaction_number, ph.date, ph.store_number, ph.time) == ("11112222", MAY01, "042", "08:00")
    assert refs(r, ph.id) == {(card.id, "exact"), (misc.id, "exact")}


def test_placeholder_ids_are_stable_and_hide_card_numbers():
    d = Docs()
    txn = d.txn("1", MAR14, "001", payments=[card_payment(-2500)])
    first = resolve(IID, [txn]).placeholders[0]
    second = resolve(IID, [txn]).placeholders[0]
    assert first.id == second.id
    assert first.id.startswith("ph-gift_card-") and CARD not in first.id
    assert first.title == "Gift Card …0123"


def test_saving_the_real_transaction_promotes_the_placeholder():
    d = Docs()
    card = d.card(CARD, "11112222", MAY01, "042")
    misc = d.misc("11112222")
    real = d.txn("11112222", MAY01, "042", "003")
    r = resolve(IID, [card, misc, real])
    assert r.placeholders == []
    assert refs(r, real.id) == {(card.id, "exact"), (misc.id, "exact")}


def test_a_different_date_does_not_promote():
    d = Docs()
    card = d.card(CARD, "11112222", MAY01, "042")
    misc = d.misc("11112222")
    other_day = d.txn("11112222", date(2026, 5, 2), "042")
    r = resolve(IID, [card, misc, other_day])
    assert len(r.placeholders) == 1  # the activation still points at 05-01


def test_history_without_store_gives_a_placeholder_with_no_store():
    d = Docs()
    card = d.card("999", "1", MAR14, "001", history=[history("777", MAY01, None, -4000)])
    r = resolve(IID, [card])
    ph = next(p for p in r.placeholders if p.transaction_number == "777")
    assert ph.store_number is None
    assert ph.title == "Transaction 777 · 05-01-2026"
    # Any store promotes it.
    r2 = resolve(IID, [card, d.txn("777", MAY01, "123")])
    assert not any(p.transaction_number == "777" for p in r2.placeholders)


# ---- Sign convention ----


def test_transaction_payments_prefill_card_history_with_the_sign_flipped():
    d = Docs()
    txn = d.txn("00482913", MAR14, "042", payments=[card_payment(-2500), card_payment(4000)])
    r = resolve(IID, [txn])
    card = r.placeholders[0]
    assert [h.amount_cents for h in card.history] == [2500, -4000]
    first = card.history[0]
    assert (first.transaction_number, first.date, first.time, first.store_number) == ("00482913", MAR14, "10:00", "042")


def test_card_history_prefills_a_transaction_payment_with_the_sign_flipped():
    d = Docs()
    card = d.card(CARD, "1", MAR14, "001", history=[history("11112222", MAY01, "042", -4000)])
    ph = next(p for p in resolve(IID, [card]).placeholders if p.transaction_number == "11112222")
    assert [(p.type, p.gift_card_number, p.amount_cents) for p in ph.payments] == [("gift_card", CARD, 4000)]


def test_a_blank_history_amount_gives_a_blank_payment_amount():
    d = Docs()
    card = d.card("998", "1", MAR14, "001", history=[history("778", MAY01, "042", None)])
    ph = next(p for p in resolve(IID, [card]).placeholders if p.transaction_number == "778")
    assert ph.payments[0].amount_cents is None


def test_transaction_and_order_payments_add_history_but_misc_payments_do_not():
    d = Docs()
    txn = d.txn("1", MAR14, "001", payments=[card_payment(-2500)])
    order = d.order("5", [card_payment(100)])
    misc = d.misc(payments=[card_payment(300)])
    r = resolve(IID, [txn, order, misc])
    card = r.placeholders[0]
    assert [h.type for h in card.history] == ["transaction", "online_order"]
    assert refs(r, card.id) == {(txn.id, "exact"), (order.id, "exact"), (misc.id, "exact")}


def test_order_payment_prefills_an_order_history_row():
    d = Docs()
    order = d.order("88812345", [card_payment(3000)], pickup="017")
    card = resolve(IID, [order]).placeholders[0]
    row = card.history[0]
    assert (row.type, row.order_number, row.transaction_number) == ("online_order", "88812345", None)
    assert (row.date, row.time, row.store_number) == (date(2026, 1, 1), "10:00", "017")
    assert (row.amount_cents, row.activation) == (-3000, False)


def test_an_order_without_a_pickup_store_prefills_a_blank_store():
    d = Docs()
    card = resolve(IID, [d.order("5", [card_payment(100)])]).placeholders[0]
    assert card.history[0].store_number is None


def test_no_prefilled_card_history_row_is_the_activation():
    d = Docs()
    txn = d.txn("1", MAR14, "001", payments=[card_payment(-2500)])
    order = d.order("5", [card_payment(100)])
    card = resolve(IID, [txn, order]).placeholders[0]
    assert not any(row.activation for row in card.history)


# ---- Online Order history rows ----


def test_order_activation_row_links_order_to_card():
    d = Docs()
    order = d.order("88812345", [PaymentOut(type="cash", amount_cents=5000)])
    card = d.card(CARD, act_order="88812345")
    r = resolve(IID, [order, card])
    assert r.placeholders == []
    assert link_kinds(r, card.id, order.id) == {("activated", "gift_card_activation", "exact")}


def test_order_history_row_is_a_used_in_link():
    d = Docs()
    order = d.order("88812345", [PaymentOut(type="cash", amount_cents=100)])
    card = d.card(CARD, "1", history=[order_history("88812345", MAR20, amount=-2000)])
    r = resolve(IID, [order, card])
    assert link_kinds(r, card.id, order.id) == {("used_in", "gift_card_history", "exact")}


def test_order_rows_match_by_number_only():
    d = Docs()
    order = d.order("88812345", [PaymentOut(type="cash", amount_cents=100)], pickup="017")
    card = d.card(CARD, "1", history=[order_history("88812345", MAY01, store="099")])  # different date and store
    r = resolve(IID, [order, card])
    assert link_kinds(r, card.id, order.id) == {("used_in", "gift_card_history", "exact")}
    assert not any(p.type == "online_order" for p in r.placeholders)


def test_unknown_order_activation_makes_a_prefilled_placeholder_without_payments():
    d = Docs()
    card = d.card(CARD, act_order="88812345", act_date=MAR20)
    ph = resolve(IID, [card]).placeholders[0]
    assert (ph.type, ph.order_number, ph.placed_date, ph.placed_time) == ("online_order", "88812345", MAR20, "08:00")
    assert ph.payments == []


def test_unknown_order_history_row_prefills_a_payment_with_the_sign_flipped():
    d = Docs()
    card = d.card(CARD, "1", history=[order_history("88812345", MAR20, amount=-2000)])
    ph = next(p for p in resolve(IID, [card]).placeholders if p.type == "online_order")
    assert (ph.placed_date, ph.placed_time) == (MAR20, "09:30")
    assert [(p.type, p.gift_card_number, p.amount_cents) for p in ph.payments] == [("gift_card", CARD, 2000)]


def test_order_placeholder_fields_are_prefilled_only_when_rows_agree():
    d = Docs()
    one = d.card("111", "1", history=[order_history("88812345", MAR20, store="017")])
    two = d.card("222", "1", history=[order_history("88812345", MAY01, store=None)])
    ph = next(p for p in resolve(IID, [one, two]).placeholders if p.type == "online_order")
    assert ph.placed_date is None  # the dates disagree
    assert ph.placed_time == "09:30"  # the times agree
    assert ph.pickup_store_number == "017"  # a blank store gives no value, so it doesn't disagree
    three = d.card("333", "1", history=[order_history("88812345", MAR20, store="042")])
    ph = next(p for p in resolve(IID, [one, three]).placeholders if p.type == "online_order")
    assert ph.pickup_store_number is None  # 017 and 042 disagree


def test_order_activation_and_order_payment_give_two_link_kinds():
    """The order activated the card and also paid with it: one activated and one used_in link."""
    d = Docs()
    card = d.card(CARD, act_order="88812345")
    order = d.order("88812345", [card_payment(-5000)])
    r = resolve(IID, [card, order])
    kinds = {link.kind for link in r.links if {link.source_id, link.target_id} == {card.id, order.id}}
    assert kinds == {"activated", "used_in"}


def test_misc_order_reference_makes_an_online_order_placeholder():
    d = Docs()
    r = resolve(IID, [d.misc(order_number="88")])
    assert [p.title for p in r.placeholders] == ["Online Order 88"]


# ---- Deleting ----


def test_deleting_brings_placeholders_back_or_removes_them():
    d = Docs()
    txn = d.txn("1", MAR14, "001")
    card = d.card("123", "1", MAR14)
    assert resolve(IID, [txn, card]).placeholders == []
    assert len(resolve(IID, [card]).placeholders) == 1  # the matched transaction was deleted
    assert resolve(IID, [txn]).placeholders == []  # the only referencer was deleted


def test_exact_beats_ambiguous_for_the_same_source():
    """A card's history is ambiguous between A and B, but A also paid with the card."""
    d = Docs()
    a = d.txn("5", MAR14, "042", "001", payments=[card_payment(100, "321")])
    b = d.txn("5", MAR14, "042", "002")
    card = d.card("321", "9", MAR14, history=[history("5", MAR14, "042")])
    r = resolve(IID, [a, b, card])
    assert refs(r, a.id) == {(card.id, "exact")}
    assert refs(r, b.id) == {(card.id, "ambiguous")}
    assert refs(r, card.id) == {(a.id, "exact")}
