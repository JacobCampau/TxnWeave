import { useEffect, useId, useRef, useState, type RefObject } from "react";
import type { Core } from "cytoscape";
import { runLayoutForAspect } from "../graph/cytoscapeConfig";
import { collectPositions } from "../graph/placement";
import { palette } from "../styles/palette";
import type { Positions } from "../types/graph";

type Orientation = "landscape" | "portrait";

// D36: the two image sizes.
const SIZES: Record<Orientation, { width: number; height: number }> = {
    landscape: { width: 1920, height: 1080 },
    portrait: { width: 1080, height: 1920 },
};
const MARGIN = 40; // px of mist around the graph in the image
const LEGEND_MARGIN = 24; // px from the image's bottom-left corner

interface ExportDialogProps {
    open: boolean;
    cy: Core | null;
    legendRef: RefObject<SVGSVGElement | null>; // set only while the legend is on (D37)
    fileName: string; // "<investigation-name>-graph.png"
    onClose: () => void;
    onError: (message: string) => void;
}

// The positions and view from just before the dialog opened: the saved positions (D8).
interface Snapshot {
    positions: Positions;
    zoom: number;
    pan: { x: number; y: number };
}

// Loads a Blob (the graph PNG, or the legend as SVG) as an image to draw on the canvas.
function blobToImage(blob: Blob): Promise<HTMLImageElement> {
    const url = URL.createObjectURL(blob);
    return new Promise((resolve, reject) => {
        const image = new Image();
        image.onload = () => {
            URL.revokeObjectURL(url);
            resolve(image);
        };
        image.onerror = () => {
            URL.revokeObjectURL(url);
            reject(new Error("image"));
        };
        image.src = url;
    });
}

// The legend overlay as an image, for the PNG (D37).
function svgToImage(svg: SVGSVGElement): Promise<HTMLImageElement> {
    return blobToImage(new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml" }));
}

// Export PNG with a live orientation preview (D36, UI-32). Choosing Landscape or Portrait lays the
// on-screen graph out in that shape so the user sees what they will get. Export and Cancel both
// put every node back where it was saved; nothing is ever sent to the layout API.
export default function ExportDialog({ open, cy, legendRef, fileName, onClose, onError }: ExportDialogProps) {
    const dialogRef = useRef<HTMLDialogElement>(null);
    const snapshot = useRef<Snapshot | null>(null);
    const [orientation, setOrientation] = useState<Orientation>("landscape");
    const [busy, setBusy] = useState(false);
    const titleId = useId();

    // Opening: remember the saved positions, stop dragging, and apply Landscape (UI-32).
    useEffect(() => {
        const dialog = dialogRef.current;
        if (!dialog || !cy) return;
        if (open && !dialog.open) {
            snapshot.current = { positions: collectPositions(cy), zoom: cy.zoom(), pan: { ...cy.pan() } };
            cy.autoungrabify(true); // no drags, so no position from the preview is ever saved
            setOrientation("landscape");
            void runLayoutForAspect(cy, 16 / 9);
            dialog.show(); // not modal: the graph behind stays visible while it re-arranges
        } else if (!open && dialog.open) {
            dialog.close();
        }
    }, [open, cy]);

    function restore() {
        const saved = snapshot.current;
        if (cy && saved) {
            cy.nodes().positions((node) => saved.positions[node.id()] ?? node.position());
            cy.viewport({ zoom: saved.zoom, pan: saved.pan });
            cy.autoungrabify(false);
        }
        snapshot.current = null;
    }

    function close() {
        restore();
        onClose();
    }

    function choose(next: Orientation) {
        if (!cy) return;
        setOrientation(next);
        const { width, height } = SIZES[next];
        void runLayoutForAspect(cy, width / height); // deterministic: switching back gives the same result
    }

    async function exportPng() {
        if (!cy) return;
        setBusy(true);
        try {
            const { width, height } = SIZES[orientation];
            const graphBlob = await cy.png({
                output: "blob-promise",
                full: true,
                bg: palette.mist,
                maxWidth: width - MARGIN * 2,
                maxHeight: height - MARGIN * 2,
            });
            const graph = await blobToImage(graphBlob);

            const canvas = document.createElement("canvas");
            canvas.width = width;
            canvas.height = height;
            const context = canvas.getContext("2d");
            if (!context) throw new Error("canvas");
            context.fillStyle = palette.mist;
            context.fillRect(0, 0, width, height);
            context.drawImage(graph, (width - graph.width) / 2, (height - graph.height) / 2);

            // The legend is in the image only while it is on (D37).
            if (legendRef.current) {
                const legend = await svgToImage(legendRef.current);
                context.drawImage(legend, LEGEND_MARGIN, height - LEGEND_MARGIN - legend.height);
            }

            const png = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
            if (!png) throw new Error("png");
            const link = document.createElement("a");
            link.href = URL.createObjectURL(png);
            link.download = fileName;
            link.click();
            URL.revokeObjectURL(link.href);
        } catch {
            onError("Error: Couldn't create the PNG. Try again.");
        } finally {
            setBusy(false);
            close(); // UI-32: Export restores the saved positions too
        }
    }

    return (
        <dialog
            ref={dialogRef}
            className="confirm-dialog export-dialog"
            aria-labelledby={titleId}
            onKeyDown={(event) => {
                if (event.key === "Escape") {
                    event.preventDefault();
                    close(); // Esc is Cancel
                }
            }}
        >
            <h2 id={titleId}>Export PNG</h2>
            <fieldset className="export-dialog__orientation">
                <legend>Orientation</legend>
                <label>
                    <input type="radio" name="export-orientation" checked={orientation === "landscape"} onChange={() => choose("landscape")} />
                    Landscape (1920 × 1080)
                </label>
                <label>
                    <input type="radio" name="export-orientation" checked={orientation === "portrait"} onChange={() => choose("portrait")} />
                    Portrait (1080 × 1920)
                </label>
            </fieldset>
            <div className="confirm-dialog__actions">
                <button type="button" className="button button--primary" aria-disabled={busy} onClick={() => !busy && void exportPng()}>
                    Export
                </button>
                <button type="button" className="button button--secondary" onClick={close}>
                    Cancel
                </button>
            </div>
        </dialog>
    );
}
