import { describe, expect, it } from "vitest";
import { movableSet, startingSpots, type PlacementInput } from "../graph/placement";

// D38 and UI-38 step 3, on plain data.
function input(placed: Record<string, [number, number]>, newIds: string[], edges: [string, string][]): PlacementInput {
    const neighbors = new Map<string, string[]>();
    for (const [a, b] of edges) {
        neighbors.set(a, [...(neighbors.get(a) ?? []), b]);
        neighbors.set(b, [...(neighbors.get(b) ?? []), a]);
    }
    return {
        placed: new Map(Object.entries(placed).map(([id, [x, y]]) => [id, { x, y }])),
        newIds,
        neighbors,
    };
}

describe("startingSpots", () => {
    it("puts a new node 60 px from its placed neighbors' centroid", () => {
        const spots = startingSpots(input({ a: [0, 0], b: [100, 0] }, ["n"], [["n", "a"], ["n", "b"]]));
        // Index 0, so the angle is 0: straight to the right of the centroid (50, 0).
        expect(spots.get("n")).toEqual({ x: 110, y: 0 });
    });

    it("turns 137.5 degrees for each new node", () => {
        const spots = startingSpots(input({ a: [0, 0] }, ["n0", "n1"], [["n0", "a"], ["n1", "a"]]));
        const angle = (137.5 * Math.PI) / 180;
        expect(spots.get("n1")!.x).toBeCloseTo(60 * Math.cos(angle));
        expect(spots.get("n1")!.y).toBeCloseTo(60 * Math.sin(angle));
    });

    it("uses new nodes placed earlier in the same pass as neighbors", () => {
        const spots = startingSpots(input({ a: [0, 0] }, ["n0", "n1"], [["n0", "a"], ["n1", "n0"]]));
        const n0 = spots.get("n0")!;
        const angle = (137.5 * Math.PI) / 180;
        expect(spots.get("n1")!.x).toBeCloseTo(n0.x + 60 * Math.cos(angle));
    });

    it("stacks unconnected new nodes in a column right of the placed nodes", () => {
        const spots = startingSpots(input({ a: [0, -20], b: [300, 40] }, ["x", "y"], []));
        expect(spots.get("x")).toEqual({ x: 450, y: -20 });
        expect(spots.get("y")).toEqual({ x: 450, y: 60 });
    });

    it("gives the same answer every time", () => {
        const data = input({ a: [0, 0], b: [50, 50] }, ["n", "m"], [["n", "a"]]);
        expect(startingSpots(data)).toEqual(startingSpots(data));
    });
});

describe("movableSet", () => {
    it("holds the new nodes, their neighbors and nodes within 150 px of a starting spot", () => {
        const data = input(
            { a: [0, 0], near: [150, 50], far: [1000, 1000], other: [-500, 0] },
            ["n"],
            [["n", "a"], ["other", "far"]],
        );
        const spots = startingSpots(data); // n starts at (60, 0)
        expect([...movableSet(data, spots)].sort()).toEqual(["a", "n", "near"]);
    });
});
