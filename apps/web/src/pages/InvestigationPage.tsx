import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import type { Core } from "cytoscape";
import ApiErrorBanner from "../components/ApiErrorBanner";
import ExportDialog from "../components/ExportDialog";
import GraphCanvas from "../components/GraphCanvas";
import GraphLegend from "../components/GraphLegend";
import GraphToolbar from "../components/GraphToolbar";
import PropertyPanel, { type ConnectedNode } from "../components/PropertyPanel";
import { errorMessage } from "../api/client";
import { getGraph } from "../api/graphApi";
import { putLayout } from "../api/layoutApi";
import { getSettings } from "../api/settingsApi";
import { useToast } from "../components/Toast";
import { runLayout } from "../graph/cytoscapeConfig";
import { toElements } from "../graph/graphMapper";
import { collectPositions } from "../graph/placement";
import type { ListedDocument } from "../types/document";
import type { GraphOut } from "../types/graph";
import type { InvestigationSettings } from "../types/settings";

interface InvestigationPageProps {
    investigationId: number;
    investigationName: string | null; // for the PNG's file name
    documents: ListedDocument[]; // the same list the Documents page shows; the panel reads it
    onSetImportance: (docId: string, important: boolean) => Promise<void>; // BD28; throws on failure
}

interface Loaded {
    graph: GraphOut;
    settings: InvestigationSettings;
}

// Investigation page (route "/"): the auto-generated graph. The page is mounted again every time
// the user navigates to it, so it always shows the graph after the latest document save (UI-8).
// "<investigation-name>-graph.png" (UI-7), without characters file systems refuse.
function pngFileName(name: string | null): string {
    const base = (name ?? "Untitled investigation").replace(/[\\/:*?"<>|]+/g, "-").trim();
    return `${base || "investigation"}-graph.png`;
}

export default function InvestigationPage({
    investigationId,
    investigationName,
    documents,
    onSetImportance,
}: InvestigationPageProps) {
    const navigate = useNavigate();
    const showToast = useToast();
    const [loaded, setLoaded] = useState<Loaded | null>(null);
    // true when the current graph came from a refetch that keeps the zoom and pan (UI-26).
    const [keepView, setKeepView] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [attempt, setAttempt] = useState(0); // bumped by Retry
    const [cy, setCy] = useState<Core | null>(null);
    const [showEdgeLabels, setShowEdgeLabels] = useState(true); // on by default (UI-7)
    const [selectedId, setSelectedId] = useState<string | null>(null);
    // D37: off on every open. App state only, never browser storage (UI-33, D34).
    const [showLegend, setShowLegend] = useState(false);
    const [exporting, setExporting] = useState(false);
    const legendRef = useRef<SVGSVGElement>(null);

    // The graph and the settings load together (UI-29).
    useEffect(() => {
        let current = true;
        setLoaded(null);
        setKeepView(false);
        setError(null);
        Promise.all([getGraph(investigationId), getSettings(investigationId)])
            .then(([graph, settings]) => current && setLoaded({ graph, settings }))
            .catch((reason) => current && setError(errorMessage(reason)));
        return () => {
            current = false; // ignore an answer that arrives after the page closed
        };
    }, [investigationId, attempt]);

    const elements = useMemo(() => (loaded ? toElements(loaded.graph) : []), [loaded]);

    const selectedDoc = documents.find((doc) => doc.id === selectedId);

    // The nodes joined to the selected one by an edge, in either direction (UI-6).
    const connected = useMemo((): ConnectedNode[] => {
        if (!loaded || !selectedId) return [];
        const ids = new Set<string>();
        for (const edge of loaded.graph.elements.edges) {
            if (edge.data.source === selectedId) ids.add(edge.data.target);
            if (edge.data.target === selectedId) ids.add(edge.data.source);
        }
        return documents.filter((doc) => ids.has(doc.id)).map((doc) => ({ id: doc.id, title: doc.title }));
    }, [loaded, selectedId, documents]);

    const closePanel = useCallback(() => setSelectedId(null), []);

    // UI-26: the graph again, with the same settings, selection, zoom and pan.
    async function refetchGraph() {
        try {
            const graph = await getGraph(investigationId);
            setLoaded((prev) => prev && { graph, settings: prev.settings });
            setKeepView(true);
        } catch (reason) {
            showToast(errorMessage(reason), "error");
        }
    }

    // The PropertyPanel's Important checkbox (D31). Resolves false when the save failed.
    async function toggleImportant(docId: string, important: boolean): Promise<boolean> {
        try {
            await onSetImportance(docId, important);
        } catch (reason) {
            showToast(errorMessage(reason), "error");
            return false;
        }
        await refetchGraph(); // edges gain or lose the important style
        return true;
    }

    // UI-37, after the confirm: the full layout (the same one a first open gives), then PUT.
    async function relayout() {
        if (!cy) return;
        await runLayout(cy);
        putLayout(investigationId, collectPositions(cy)).catch(() =>
            showToast("Couldn't save the new layout", "error"),
        );
    }

    return (
        <div className="investigation-page">
            {error && <ApiErrorBanner message={error} onRetry={() => setAttempt((n) => n + 1)} />}
            <GraphToolbar
                cy={cy}
                hasNodes={elements.length > 0}
                showEdgeLabels={showEdgeLabels}
                onToggleEdgeLabels={setShowEdgeLabels}
                onRelayout={() => void relayout()}
                onExport={() => setExporting(true)}
                showLegend={showLegend}
                onToggleLegend={setShowLegend}
            />
            <div className="investigation-page__body">
                <section className="investigation-canvas" aria-label="Graph">
                    {loaded ? (
                        <GraphCanvas
                            investigationId={investigationId}
                            elements={elements}
                            keepView={keepView}
                            settings={loaded.settings}
                            showEdgeLabels={showEdgeLabels}
                            selectedId={selectedId}
                            onSelect={setSelectedId}
                            onReady={setCy}
                        />
                    ) : (
                        !error && <span className="spinner" aria-label="Loading graph" /> // UI-5
                    )}
                    {loaded && showLegend && (
                        <div className="graph-legend-overlay">
                            <GraphLegend settings={loaded.settings} svgRef={legendRef} />
                        </div>
                    )}
                </section>
                {selectedDoc && (
                    <PropertyPanel
                        doc={selectedDoc}
                        connected={connected}
                        onSelect={setSelectedId}
                        onEdit={(id) => navigate(`/documents?doc=${encodeURIComponent(id)}`)}
                        onToggleImportant={toggleImportant}
                        onClose={closePanel}
                    />
                )}
            </div>
            <ExportDialog
                open={exporting}
                cy={cy}
                legendRef={legendRef}
                fileName={pngFileName(investigationName)}
                onClose={() => setExporting(false)}
                onError={(message) => showToast(message, "error")}
            />
        </div>
    );
}
