"""Saved node positions (node-positions.md "Schemas", BD35, BD36)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

# A saved document ID ("12") or a placeholder ID ("ph-gift_card-5f4bd08dab58"). There are no Misc
# placeholders (3.5). Node IDs never contain card numbers (3.6, B13).
NODE_ID_PATTERN = r"^([1-9][0-9]{0,18}|ph-(transaction|gift_card|online_order)-[0-9a-f]{12})$"
MAX_COORDINATE = 1_000_000
MAX_ENTRIES = 5_000

NodeId = Annotated[str, StringConstraints(pattern=NODE_ID_PATTERN)]


class Position(BaseModel):
    """Cytoscape model coordinates. NaN and infinity are a 422."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    x: float = Field(ge=-MAX_COORDINATE, le=MAX_COORDINATE)
    y: float = Field(ge=-MAX_COORDINATE, le=MAX_COORDINATE)


class LayoutIn(BaseModel):
    """The body of PUT and PATCH .../layout. An empty map is valid."""

    model_config = ConfigDict(extra="forbid")

    positions: dict[NodeId, Position]

    @field_validator("positions")
    @classmethod
    def at_most_5000(cls, positions: dict[str, Position]) -> dict[str, Position]:
        if len(positions) > MAX_ENTRIES:
            raise ValueError(f"At most {MAX_ENTRIES} positions")
        return positions
