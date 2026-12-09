import { palette } from "../styles/palette";
import type { DocumentType } from "../types/document";
import type { InvestigationSettings } from "../types/settings";

// Turns investigation settings into Cytoscape style values (the frontend builds the
// stylesheet from the settings). buildStylesheet in cytoscapeConfig.ts reads these,
// so the graph and the settings page always agree.

export function nodeStyleFor(type: DocumentType, settings: InvestigationSettings) {
    const { color, shape } = settings.node_styles[type];
    return {
        "background-color": palette[color],
        shape,
        "border-width": 2,
        "border-color": palette.ink, // every node keeps its 2px ink border
    };
}

export function importantEdgeColor(settings: InvestigationSettings): string {
    return palette[settings.important_edge_color];
}
