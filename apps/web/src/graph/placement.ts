import type { Core } from "cytoscape";
import type { Point, Positions } from "../types/graph";
import { runCose } from "./cytoscapeConfig";

// Placing new nodes on a graph that already has saved positions (D38, UI-38 step 3). A "new node"
// is any node the backend sent without a `position`. Only the new nodes and the nodes nearest to
// them may move; every other node stays exactly where it was saved.
//
// startingSpots and movableSet are pure (plain data in, plain data out) so they can be unit-tested
// without Cytoscape. placeNewNodes applies them to the live graph.

const NEIGHBOR_OFFSET = 60; // px from the neighbors' centroid
const GOLDEN_ANGLE_DEG = 137.5; // spreads several new nodes around the same neighbors
const COLUMN_GAP = 150; // px to the right of the placed nodes, for new nodes with no placed neighbor
const COLUMN_STEP = 80; // px between nodes in that column
export const NEARBY_RADIUS = 150; // nodes this close to a new node's starting spot may move
const MOVED_THRESHOLD = 0.5; // px; smaller changes aren't worth saving

export interface PlacementInput {
    placed: ReadonlyMap<string, Point>; // nodes with a saved position
    newIds: readonly string[]; // nodes without one, in backend order (3.12)
    neighbors: ReadonlyMap<string, readonly string[]>; // node ID to the IDs one edge away, either direction
}

// One starting spot per new node, worked out one at a time in backend order:
// - if any neighbor already has a spot (including new nodes placed earlier in this pass): the
//   neighbors' centroid, plus 60 px at an angle of 137.5° × (the node's index among the new nodes);
// - otherwise: a column 150 px right of the placed nodes' bounding box, 80 px apart, starting
//   at its top edge.
export function startingSpots({ placed, newIds, neighbors }: PlacementInput): Map<string, Point> {
    const known = new Map(placed);
    const spots = new Map<string, Point>();

    const placedPoints = [...placed.values()];
    const right = placedPoints.length > 0 ? Math.max(...placedPoints.map((p) => p.x)) : 0;
    const top = placedPoints.length > 0 ? Math.min(...placedPoints.map((p) => p.y)) : 0;
    let inColumn = 0;

    newIds.forEach((id, index) => {
        const anchors = (neighbors.get(id) ?? []).map((n) => known.get(n)).filter((p): p is Point => p !== undefined);
        let spot: Point;
        if (anchors.length > 0) {
            const cx = anchors.reduce((sum, p) => sum + p.x, 0) / anchors.length;
            const cy = anchors.reduce((sum, p) => sum + p.y, 0) / anchors.length;
            const angle = (GOLDEN_ANGLE_DEG * index * Math.PI) / 180;
            spot = { x: cx + NEIGHBOR_OFFSET * Math.cos(angle), y: cy + NEIGHBOR_OFFSET * Math.sin(angle) };
        } else {
            spot = { x: right + COLUMN_GAP, y: top + COLUMN_STEP * inColumn };
            inColumn += 1;
        }
        spots.set(id, spot);
        known.set(id, spot);
    });
    return spots;
}

// The nodes the layout may move: the new nodes, their direct neighbors, and any placed node within
// 150 px (center to center) of a new node's starting spot. Everything else is locked.
export function movableSet(
    { placed, newIds, neighbors }: PlacementInput,
    spots: ReadonlyMap<string, Point>,
): Set<string> {
    const movable = new Set<string>(newIds);
    for (const id of newIds) {
        for (const neighbor of neighbors.get(id) ?? []) movable.add(neighbor);
    }
    for (const [id, p] of placed) {
        for (const spot of spots.values()) {
            if (Math.hypot(p.x - spot.x, p.y - spot.y) <= NEARBY_RADIUS) {
                movable.add(id);
                break;
            }
        }
    }
    return movable;
}

// Every node's current position, by ID. `ids` limits it to those nodes.
export function collectPositions(cy: Core, ids?: Iterable<string>): Positions {
    const out: Positions = {};
    const nodes = ids ? [...ids].map((id) => cy.getElementById(id)) : cy.nodes().toArray();
    for (const node of nodes) {
        if (node.nonempty()) {
            const { x, y } = node.position();
            out[node.id()] = { x, y };
        }
    }
    return out;
}

// The graph's edges as a neighbor map, both directions.
function neighborMap(cy: Core): Map<string, string[]> {
    const map = new Map<string, string[]>();
    const add = (a: string, b: string) => map.set(a, [...(map.get(a) ?? []), b]);
    cy.edges().forEach((edge) => {
        add(edge.source().id(), edge.target().id());
        add(edge.target().id(), edge.source().id());
    });
    return map;
}

// Places the new nodes on the live graph (D38) and resolves to the IDs whose position changed:
// the new nodes plus every node the layout moved by more than 0.5 px. Those are the ones to PATCH.
export async function placeNewNodes(cy: Core, newIds: readonly string[]): Promise<string[]> {
    const newSet = new Set(newIds);
    const placed = new Map<string, Point>();
    cy.nodes().forEach((node) => {
        if (!newSet.has(node.id())) placed.set(node.id(), { ...node.position() });
    });

    const input: PlacementInput = { placed, newIds, neighbors: neighborMap(cy) };
    const spots = startingSpots(input);
    const movable = movableSet(input, spots);
    for (const [id, spot] of spots) cy.getElementById(id).position(spot);

    // Lock everything that must stay put, run cose from the current spots, then unlock.
    const locked = cy.nodes().filter((node) => !movable.has(node.id()));
    locked.lock();
    try {
        await runCose(cy);
    } finally {
        locked.unlock();
    }

    const changed = [...newIds];
    for (const [id, before] of placed) {
        const now = cy.getElementById(id).position();
        if (Math.hypot(now.x - before.x, now.y - before.y) > MOVED_THRESHOLD) changed.push(id);
    }
    return changed;
}
