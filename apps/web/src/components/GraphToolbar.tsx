import { useState } from "react";
import type { Core } from "cytoscape";
import { fitView, zoomBy } from "../graph/cytoscapeConfig";
import ConfirmDialog from "./ConfirmDialog";

interface GraphToolbarProps {
    cy: Core | null;
    hasNodes: boolean;
    showEdgeLabels: boolean;
    onToggleEdgeLabels: (show: boolean) => void;
    onRelayout: () => void; // runs the full layout and saves it, after the UI-37 confirm
    onExport: () => void; // opens ExportDialog (D36)
    showLegend: boolean; // D37, off by default
    onToggleLegend: (show: boolean) => void;
}

const ZOOM_STEP = 1.25;

// The Investigation toolbar (UI-7): slate with white text (color-system).
export default function GraphToolbar({
    cy,
    hasNodes,
    showEdgeLabels,
    onToggleEdgeLabels,
    onRelayout,
    onExport,
    showLegend,
    onToggleLegend,
}: GraphToolbarProps) {
    const disabled = !cy || !hasNodes;
    const [confirmingRelayout, setConfirmingRelayout] = useState(false);

    function run(action: (cy: Core) => void) {
        if (cy && hasNodes) action(cy);
    }

    // aria-disabled instead of disabled keeps the buttons focusable (as in FormShell).
    const buttonClass = disabled ? "button button--disabled" : "button button--secondary-on-dark";

    return (
        <div className="graph-toolbar" role="toolbar" aria-label="Graph tools">
            <button type="button" className={buttonClass} aria-disabled={disabled} onClick={() => run(fitView)}>
                Fit to screen
            </button>
            <button
                type="button"
                className={buttonClass}
                aria-disabled={disabled}
                aria-label="Zoom in"
                onClick={() => run((c) => zoomBy(c, ZOOM_STEP))}
            >
                +
            </button>
            <button
                type="button"
                className={buttonClass}
                aria-disabled={disabled}
                aria-label="Zoom out"
                onClick={() => run((c) => zoomBy(c, 1 / ZOOM_STEP))}
            >
                −
            </button>
            <button
                type="button"
                className={buttonClass}
                aria-disabled={disabled}
                onClick={() => run(() => setConfirmingRelayout(true))}
            >
                Re-layout
            </button>
            <label className="graph-toolbar__toggle">
                <input type="checkbox" checked={showEdgeLabels} onChange={(event) => onToggleEdgeLabels(event.target.checked)} />
                Edge labels
            </label>
            <label className="graph-toolbar__toggle">
                <input type="checkbox" checked={showLegend} onChange={(event) => onToggleLegend(event.target.checked)} />
                Legend
            </label>
            <button type="button" className={buttonClass} aria-disabled={disabled} onClick={() => run(onExport)}>
                Export PNG
            </button>

            <ConfirmDialog
                open={confirmingRelayout}
                title="Re-layout the graph?"
                message="Re-layout will replace the saved positions of every node."
                confirmLabel="Re-layout"
                confirmVariant="primary"
                onConfirm={() => {
                    setConfirmingRelayout(false);
                    onRelayout();
                }}
                onCancel={() => setConfirmingRelayout(false)}
            />
        </div>
    );
}
