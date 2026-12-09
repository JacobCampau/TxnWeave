import { describe, expect, it } from "vitest";
import { toElements } from "../graph/graphMapper";
import type { GraphOut, NodeData } from "../types/graph";

function node(id: string, extra: Partial<NodeData> = {}, position?: { x: number; y: number }) {
    const data: NodeData = {
        id, document_id: id, node_type: "transaction", status: "complete", display_key: "12345678",
        date: "2026-03-14", time: "18:05", store_number: "042", register_number: null, important: false, ...extra,
    };
    return { data, classes: "transaction", ...(position ? { position } : {}) };
}

function graph(nodes: ReturnType<typeof node>[]): GraphOut {
    return {
        investigation_id: 1, generated_at: "2026-01-01T00:00:00Z",
        counts: { nodes: nodes.length, edges: 0, incomplete_nodes: 0 },
        elements: { nodes, edges: [] },
    };
}

describe("toElements", () => {
    it("labels each node type with its primary ID", () => {
        const labels = toElements(
            graph([
                node("1"),
                node("2", { node_type: "gift_card", display_key: "…0123" }),
                node("3", { node_type: "online_order", display_key: "88" }),
                node("4", { node_type: "misc", display_key: "Suspicious call" }),
            ]),
        ).map((el) => el.data.label);
        expect(labels).toEqual(["TXN 12345678", "GC …0123", "ORD 88", "Suspicious call"]);
    });

    it("adds the store only when two transactions share a number", () => {
        const labels = toElements(graph([node("1"), node("2", { store_number: "051" })])).map((el) => el.data.label);
        expect(labels).toEqual(["TXN 12345678 · S042", "TXN 12345678 · S051"]);
    });

    it("marks incomplete nodes", () => {
        const [el] = toElements(graph([node("ph-transaction-abc", { status: "incomplete" })]));
        expect(el.data.label).toBe("TXN 12345678 (incomplete)");
    });

    it("passes a saved position through, and leaves it out otherwise", () => {
        const [placed, unplaced] = toElements(graph([node("1", {}, { x: 5, y: 6 }), node("2", { display_key: "9" })]));
        expect(placed.position).toEqual({ x: 5, y: 6 });
        expect(unplaced.position).toBeUndefined();
    });
});
