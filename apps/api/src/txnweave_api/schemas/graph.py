"""The graph payload: Cytoscape's element format.

Settings (colors and shapes) are not part of it. Full gift card numbers never appear in
it: nodes carry only the masked `display_key`.
"""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, SerializerFunctionWrapHandler, model_serializer

from txnweave_api.schemas.common import DocumentStatus, DocumentType, MatchQuality
from txnweave_api.schemas.layout import Position

EdgeKind = Literal["activated", "used_in", "related"]


class NodeData(BaseModel):
    id: str  # equal to document_id
    document_id: str
    node_type: DocumentType
    status: DocumentStatus
    display_key: str  # number, "…1234" for a card, or the Misc name
    date: dt.date | None
    time: str | None
    store_number: str | None
    register_number: str | None  # transactions only
    important: bool


class EdgeData(BaseModel):
    id: str  # e-<kind>-<source>-<target>
    source: str
    target: str
    kind: EdgeKind
    status: DocumentStatus
    match: MatchQuality
    refs: list[str]
    ref_count: int
    important: bool


class CyNode(BaseModel):
    data: NodeData
    classes: str
    position: Position | None = None  # The saved spot, read natively by Cytoscape

    @model_serializer(mode="wrap")
    def _leave_out_missing_position(self, handler: SerializerFunctionWrapHandler) -> dict:
        """A node with no saved position has no `position` key at all."""
        out = handler(self)
        if out.get("position") is None:
            out.pop("position", None)
        return out


class CyEdge(BaseModel):
    data: EdgeData
    classes: str


class GraphElements(BaseModel):
    nodes: list[CyNode]
    edges: list[CyEdge]


class GraphCounts(BaseModel):
    nodes: int
    edges: int
    incomplete_nodes: int


class GraphOut(BaseModel):
    investigation_id: int
    generated_at: dt.datetime
    counts: GraphCounts
    elements: GraphElements
