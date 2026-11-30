import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import { patchLayout, putLayout } from "../api/layoutApi";
import { buildStylesheet, fitView, runLayout } from "../graph/cytoscapeConfig";
import { collectPositions, placeNewNodes } from "../graph/placement";
import type { Positions } from "../types/graph";
import type { InvestigationSettings } from "../types/settings";
import { useToast } from "./Toast";

interface GraphCanvasProps {
    investigationId: number;
    elements: ElementDefinition[];
    // true when `elements` is a refetch that must keep the current zoom and pan (UI-26, UI-38
    // step 5). false on a page open, which fits the view.
    keepView: boolean;
    settings: InvestigationSettings;
    showEdgeLabels: boolean;
    selectedId: string | null; // the node the PropertyPanel shows
    onSelect: (nodeId: string | null) => void; // a node was clicked, or empty canvas (null)
    onReady: (cy: Core | null) => void; // hands the instance to the toolbar
}

// Drags within this time of each other are sent as one PATCH (UI-36).
const DRAG_BATCH_MS = 250;

// The read-only Cytoscape graph on the mist canvas (D7). Users can pan, zoom and drag nodes,
// but never add, link or delete them. Every node's position is saved on the server (D8, BD35).
export default function GraphCanvas({
    investigationId,
    elements,
    keepView,
    settings,
    showEdgeLabels,
    selectedId,
    onSelect,
    onReady,
}: GraphCanvasProps) {
    const containerRef = useRef<HTMLDivElement>(null);
    const cyRef = useRef<Core | null>(null);
    const navigate = useNavigate();
    const showToast = useToast();
    // The latest props and callbacks, so handlers set up once always use them.
    const onSelectRef = useRef(onSelect);
    onSelectRef.current = onSelect;
    const onReadyRef = useRef(onReady);
    onReadyRef.current = onReady;
    const investigationRef = useRef(investigationId);
    investigationRef.current = investigationId;
    const toastRef = useRef(showToast);
    toastRef.current = showToast;
    // Bumped by every new set of elements, so a slow placement for older data doesn't save.
    const generation = useRef(0);

    // Create the Cytoscape instance once, and destroy it when the page closes.
    useEffect(() => {
        const cy = cytoscape({
            container: containerRef.current,
            boxSelectionEnabled: false,
            selectionType: "single",
            minZoom: 0.2,
            maxZoom: 4,
        });
        cy.on("tap", "node", (event) => onSelectRef.current(event.target.id())); // UI-6
        cy.on("tap", (event) => {
            if (event.target === cy) onSelectRef.current(null); // empty canvas closes the panel
        });

        // UI-36: every drop goes into a batch, sent 250 ms after the last one.
        let pending: Positions = {};
        let timer: ReturnType<typeof setTimeout> | null = null;
        const flush = (keepalive: boolean) => {
            timer = null;
            if (Object.keys(pending).length === 0) return;
            const batch = pending;
            pending = {};
            patchLayout(investigationRef.current, batch, keepalive).catch(() =>
                toastRef.current("Couldn't save node position", "error"),
            );
        };
        cy.on("dragfree", "node", (event) => {
            const { x, y } = event.target.position();
            pending[event.target.id()] = { x, y };
            if (timer) clearTimeout(timer);
            timer = setTimeout(() => flush(false), DRAG_BATCH_MS);
        });
        // Closing the browser tab: send a waiting batch at once.
        const onPageHide = () => flush(true);
        window.addEventListener("pagehide", onPageHide);

        cyRef.current = cy;
        onReadyRef.current(cy);
        return () => {
            window.removeEventListener("pagehide", onPageHide);
            if (timer) clearTimeout(timer);
            flush(true); // leaving the page sends a waiting batch at once
            onReadyRef.current(null);
            cy.destroy();
            cyRef.current = null;
        };
    }, []);

    // Settings change only colors and shapes, so restyle without moving any node (UI-29).
    // Declared before the elements effect so placement measures styled nodes and labels.
    useEffect(() => {
        cyRef.current?.style(buildStylesheet(settings));
    }, [settings]);

    // New data from the backend: replace every element and place the nodes (UI-38).
    useEffect(() => {
        const cy = cyRef.current;
        if (!cy) return;
        const viewport = keepView ? { zoom: cy.zoom(), pan: { ...cy.pan() } } : null;
        cy.batch(() => {
            cy.elements().remove();
            cy.add(elements); // nodes with a saved `position` go straight there (step 1)
        });
        const current = ++generation.current;
        void arrange(cy, elements, viewport, () => current === generation.current && !cy.destroyed());
    }, [elements]); // keepView only matters together with new elements

    // Edge labels on or off (D11). Runs after new elements too, so new edges follow the toggle.
    useEffect(() => {
        cyRef.current?.edges().toggleClass("no-label", !showEdgeLabels);
    }, [showEdgeLabels, elements]);

    // Keep Cytoscape's selection in step with the page (a click in the panel's connected list).
    useEffect(() => {
        const cy = cyRef.current;
        if (!cy) return;
        cy.elements().unselect();
        if (selectedId) cy.getElementById(selectedId).select();
    }, [selectedId, elements]);

    // UI-38 steps 2 to 5. `stillCurrent` turns false if newer data arrived or the page closed
    // while a layout was running; then nothing is saved and the view is left alone.
    async function arrange(
        cy: Core,
        defs: ElementDefinition[],
        viewport: { zoom: number; pan: { x: number; y: number } } | null,
        stillCurrent: () => boolean,
    ) {
        const nodeDefs = defs.filter((def) => def.group === "nodes");
        const newIds = nodeDefs.filter((def) => !def.position).map((def) => String(def.data.id));
        const iid = investigationRef.current;

        if (nodeDefs.length > 0 && newIds.length === nodeDefs.length) {
            // Step 2: nothing has a saved position (a new or loaded investigation). Full layout, PUT.
            await runLayout(cy);
            if (!stillCurrent()) return;
            putLayout(iid, collectPositions(cy)).catch(() => toastRef.current("Couldn't save node positions", "error"));
        } else if (newIds.length > 0) {
            // Step 3: place only the new nodes (D38), then PATCH them and whatever moved.
            const changed = await placeNewNodes(cy, newIds);
            if (!stillCurrent()) return;
            patchLayout(iid, collectPositions(cy, changed)).catch(() =>
                toastRef.current("Couldn't save node positions", "error"),
            );
        }
        // Step 4 (everything placed) moves and saves nothing.

        if (!stillCurrent()) return;
        if (viewport) cy.viewport(viewport); // step 5: a refetch keeps the view
        else fitView(cy);
    }

    return (
        <>
            <div ref={containerRef} className="graph-canvas" aria-label="Investigation graph" />
            {elements.length === 0 && (
                // UI-4: the empty state.
                <div className="graph-empty">
                    <p className="empty-state">add forms to begin graphing</p>
                    <button type="button" className="button button--secondary" onClick={() => navigate("/documents")}>
                        Go to Documents
                    </button>
                </div>
            )}
        </>
    );
}
