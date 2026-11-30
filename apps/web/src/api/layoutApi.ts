import type { Positions } from "../types/graph";
import { request } from "./client";

// Saved node positions (node-positions.md, BD36). Both return 204. Positions come back through
// GET .../graph (4.5), so there is no GET here. A position is never an unsaved change (BD35).
const base = (investigationId: number) => `/investigations/${investigationId}/layout`;

// Replaces every saved position: the first layout and Re-layout (UI-37, UI-38 step 2).
export function putLayout(investigationId: number, positions: Positions): Promise<void> {
    return request(base(investigationId), { method: "PUT", body: JSON.stringify({ positions }) });
}

// Adds or updates only these nodes: drags and new-node placement (UI-36, UI-38 step 3).
// `keepalive` lets a batch still go out while the page is closing.
export function patchLayout(investigationId: number, positions: Positions, keepalive = false): Promise<void> {
    return request(base(investigationId), { method: "PATCH", body: JSON.stringify({ positions }), keepalive });
}
