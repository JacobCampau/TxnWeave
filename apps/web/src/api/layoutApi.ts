import type { Positions } from "../types/graph";
import { request } from "./client";

// Saved node positions. Both return 204. Positions come back through
// GET .../graph, so there is no GET here. A position is never an unsaved change.
const base = (investigationId: number) => `/investigations/${investigationId}/layout`;

// Replaces every saved position: the first layout and Re-layout.
export function putLayout(investigationId: number, positions: Positions): Promise<void> {
    return request(base(investigationId), { method: "PUT", body: JSON.stringify({ positions }) });
}

// Adds or updates only these nodes: drags and new-node placement.
// `keepalive` lets a batch still go out while the page is closing.
export function patchLayout(investigationId: number, positions: Positions, keepalive = false): Promise<void> {
    return request(base(investigationId), { method: "PATCH", body: JSON.stringify({ positions }), keepalive });
}
