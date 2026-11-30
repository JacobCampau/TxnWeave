"""Saved node positions (node-positions.md section 8, BD35 to BD37).

The backend only stores and returns positions the frontend sends; it never lays anything out.
No function here touches `investigations.updated_at`: a position is not an unsaved change
(BD35), so `has_unsaved_changes` and the Resume row's "Last saved" stay as they were.
"""

from collections.abc import Iterable, Mapping

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from txnweave_api.db import models
from txnweave_api.schemas.layout import Position

Positions = dict[str, tuple[float, float]]


def get_positions(session: Session, investigation_id: int) -> Positions:
    """Every stored row of the investigation, node ID to (x, y). GET /graph uses it (8.4)."""
    rows = session.scalars(select(models.NodePosition).where(models.NodePosition.investigation_id == investigation_id))
    return {row.node_id: (row.x, row.y) for row in rows}


def replace_positions(session: Session, investigation_id: int, positions: Mapping[str, Position]) -> None:
    """PUT (8.1): the given map becomes the whole layout. Commits."""
    session.execute(delete(models.NodePosition).where(models.NodePosition.investigation_id == investigation_id))
    session.add_all(
        models.NodePosition(investigation_id=investigation_id, node_id=node_id, x=p.x, y=p.y)
        for node_id, p in positions.items()
    )
    session.commit()


def upsert_positions(session: Session, investigation_id: int, positions: Mapping[str, Position]) -> None:
    """PATCH (8.2): add or update only the listed nodes. Commits."""
    if positions:
        statement = insert(models.NodePosition).values(
            [{"investigation_id": investigation_id, "node_id": node_id, "x": p.x, "y": p.y} for node_id, p in positions.items()]
        )
        statement = statement.on_conflict_do_update(
            index_elements=["investigation_id", "node_id"],
            set_={"x": statement.excluded.x, "y": statement.excluded.y},
        )
        session.execute(statement)
    session.commit()


def delete_position(session: Session, investigation_id: int, node_id: str) -> None:
    """Removes one row without committing: the caller's document delete commits it (8.5)."""
    session.execute(
        delete(models.NodePosition).where(
            models.NodePosition.investigation_id == investigation_id,
            models.NodePosition.node_id == node_id,
        )
    )


def inherit_promoted_position(session: Session, investigation_id: int, doc_id: int, gone_ids: Iterable[str]) -> None:
    """BD37, 8.6 steps 4 and 5. `gone_ids` are the placeholders of the saved document's type that
    the write made disappear, in graph order. Doesn't commit: it is part of the document write."""
    own_id = str(doc_id)
    if session.get(models.NodePosition, (investigation_id, own_id)) is not None:
        return  # the user already placed this document: keep its spot
    for placeholder_id in gone_ids:
        row = session.get(models.NodePosition, (investigation_id, placeholder_id))
        if row is not None:
            session.add(models.NodePosition(investigation_id=investigation_id, node_id=own_id, x=row.x, y=row.y))
            session.delete(row)
            return
