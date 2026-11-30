"""Layout endpoints (node-positions.md "Interfaces", BD36). Thin: the work is in layout_service.

Positions come back through GET .../graph (4.5), so there is no GET here.
"""

from fastapi import APIRouter, Response

from txnweave_api.db.database import SessionDep
from txnweave_api.schemas.layout import LayoutIn
from txnweave_api.services import layout_service
from txnweave_api.services.document_service import require_investigation

router = APIRouter(prefix="/investigations/{investigation_id}/layout", tags=["layout"])


@router.put("", status_code=204)
def replace_layout(investigation_id: int, body: LayoutIn, session: SessionDep):
    """First layout and Re-layout: replaces every saved position (8.1)."""
    require_investigation(session, investigation_id)
    layout_service.replace_positions(session, investigation_id, body.positions)
    return Response(status_code=204)


@router.patch("", status_code=204)
def update_layout(investigation_id: int, body: LayoutIn, session: SessionDep):
    """Drags and new-node placement: adds or updates only the listed nodes (8.2)."""
    require_investigation(session, investigation_id)
    layout_service.upsert_positions(session, investigation_id, body.positions)
    return Response(status_code=204)
