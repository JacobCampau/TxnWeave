"""The graph: saved documents, placeholders and merged links become
Cytoscape nodes and edges.

`build_graph` is pure: it takes the output of relationship resolution and touches no
database. `get_graph` is the thin wrapper the route calls.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from txnweave_api.schemas.documents import AnyDocumentOut, GiftCardOut, OnlineOrderOut, TransactionOut
from txnweave_api.schemas.graph import (
    CyEdge,
    CyNode,
    EdgeData,
    EdgeKind,
    GraphCounts,
    GraphElements,
    GraphOut,
    NodeData,
)
from txnweave_api.schemas.layout import Position
from txnweave_api.services import document_service, layout_service
from txnweave_api.services.relationship_service import Link, Resolution, resolve

# Cytoscape class names use dashes.
_TYPE_CLASS = {"transaction": "transaction", "gift_card": "gift-card", "online_order": "online-order", "misc": "misc"}
_KIND_CLASS = {"activated": "activated", "used_in": "used-in", "related": "related"}


# ---- Nodes ----


def _node(doc: AnyDocumentOut) -> CyNode:
    """One node per document or placeholder. The masked card number is the only form of
    it that ever goes into the graph."""
    register = None
    if isinstance(doc, TransactionOut):
        key, on, at, store, register = doc.transaction_number, doc.date, doc.time, doc.store_number, doc.register_number
    elif isinstance(doc, GiftCardOut):
        # Date, time and store come from the activation row, of either type. A placeholder has none.
        activation = doc.activation_row()
        key = f"…{(doc.gift_card_number or '')[-4:]}"
        on, at, store = (activation.date, activation.time, activation.store_number) if activation else (None, None, None)
    elif isinstance(doc, OnlineOrderOut):
        key, on, at, store = doc.order_number, doc.placed_date, doc.placed_time, doc.pickup_store_number
    else:  # Misc
        key, on, at, store = doc.name, doc.date, doc.time, None

    important = doc.important and doc.status == "complete"  # placeholders are never important
    classes = [_TYPE_CLASS[doc.type]]
    if doc.status == "incomplete":
        classes.append("incomplete")
    elif important:
        classes.append("important")

    data = NodeData(
        id=doc.id,
        document_id=doc.id,
        node_type=doc.type,
        status=doc.status,
        display_key=key or "",
        date=on,
        time=at,
        store_number=store,
        register_number=register,
        important=important,
    )
    return CyNode(data=data, classes=" ".join(classes))


# ---- Edges ----


def _edge_ends(link: Link) -> tuple[str, str]:
    """Edge direction isn't always the reference's own direction.
    A link says "source references target". Two rules point the edge the other way:
    an activation is drawn Transaction or Online Order → Gift Card, and a gift card payment row
    is drawn Gift Card → the document that paid with it."""
    if link.kind == "activated" or link.ref == "payment":
        return link.target_id, link.source_id
    return link.source_id, link.target_id


@dataclass
class _MergedEdge:
    source: str
    target: str
    kind: EdgeKind
    refs: set[str] = field(default_factory=set)
    ref_count: int = 0
    any_exact: bool = False


# When two documents are linked more than one way, the edge takes the highest kind.
_KIND_PRIORITY = {"activated": 3, "used_in": 2, "related": 1}


def _merge(links: Sequence[Link]) -> list[_MergedEdge]:
    """Every link between the same two documents, in either direction, becomes one edge.
    Example: Transaction T activated card X, and T's payment row also uses X. That is a
    T → X `activated` link and an X → T `used_in` link, drawn as one T → X `activated` edge.
    The edge takes the highest kind and that kind's direction, and keeps every ref."""
    merged: dict[frozenset[str], _MergedEdge] = {}
    for link in links:
        source, target = _edge_ends(link)
        edge = merged.setdefault(frozenset((source, target)), _MergedEdge(source, target, link.kind))
        if _KIND_PRIORITY[link.kind] > _KIND_PRIORITY[edge.kind]:
            edge.source, edge.target, edge.kind = source, target, link.kind
        edge.refs.add(link.ref)
        edge.ref_count += 1
        edge.any_exact = edge.any_exact or link.match == "exact"
    return list(merged.values())


def _edge(merged: _MergedEdge, nodes: dict[str, NodeData]) -> CyEdge:
    source, target = nodes[merged.source], nodes[merged.target]
    match = "exact" if merged.any_exact else "ambiguous"
    # Incomplete if either end is a placeholder or the match is ambiguous.
    incomplete = source.status == "incomplete" or target.status == "incomplete" or match == "ambiguous"
    important = source.important and target.important  # worked out on every call

    classes = [_KIND_CLASS[merged.kind]]
    if incomplete:
        classes.append("incomplete")
    if match == "ambiguous":
        classes.append("ambiguous")
    if important:
        classes.append("important")

    data = EdgeData(
        id=f"e-{merged.kind}-{merged.source}-{merged.target}",
        source=merged.source,
        target=merged.target,
        kind=merged.kind,
        status="incomplete" if incomplete else "complete",
        match=match,
        refs=sorted(merged.refs),
        ref_count=merged.ref_count,
        important=important,
    )
    return CyEdge(data=data, classes=" ".join(classes))


# ---- The whole graph ----


def build_graph(
    investigation_id: int,
    saved: Sequence[AnyDocumentOut],
    resolution: Resolution,
    generated_at: datetime,
    positions: Mapping[str, tuple[float, float]] | None = None,
) -> GraphOut:
    """Pure. The same input always gives the same elements. `positions` are the saved
    spots: a node found there gets `position`; IDs that aren't nodes are ignored."""
    positions = positions or {}
    documents = sorted([*saved, *resolution.placeholders], key=document_service.document_order)
    nodes = [_node(doc) for doc in documents]
    for node in nodes:
        spot = positions.get(node.data.id)
        if spot is not None:
            node.position = Position(x=spot[0], y=spot[1])
    node_data = {node.data.id: node.data for node in nodes}
    edges = sorted((_edge(m, node_data) for m in _merge(resolution.links)), key=lambda edge: edge.data.id)

    return GraphOut(
        investigation_id=investigation_id,
        generated_at=generated_at,
        counts=GraphCounts(
            nodes=len(nodes),
            edges=len(edges),
            incomplete_nodes=sum(1 for node in nodes if node.data.status == "incomplete"),
        ),
        elements=GraphElements(nodes=nodes, edges=edges),
    )


def get_graph(session: Session, investigation_id: int) -> GraphOut:
    """GET .../graph. 404 if the investigation doesn't exist; 200 with empty lists if it has
    no documents."""
    saved = document_service.saved_documents(session, investigation_id)
    positions = layout_service.get_positions(session, investigation_id)
    return build_graph(investigation_id, saved, resolve(investigation_id, saved), datetime.now(timezone.utc), positions)
