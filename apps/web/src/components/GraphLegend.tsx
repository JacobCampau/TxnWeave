import type { Ref } from "react";
import { palette, textOnLight } from "../styles/palette";
import { DOCUMENT_TYPES, DOCUMENT_TYPE_LABELS } from "../types/document";
import type { InvestigationSettings } from "../types/settings";
import { NodeShapeSvg } from "./StylePreview";

interface GraphLegendProps {
    settings: InvestigationSettings; // each type's current shape and fill (D27, UI-29)
    svgRef?: Ref<SVGSVGElement>; // the export draws this exact SVG into the PNG (D37)
}

const ROW = 26;
const CHIP = 18;
const PAD = 10;
const WIDTH = 190;
const FONT = "12px system-ui, sans-serif"; // set on the SVG itself, so the exported image matches

// The legend overlay, bottom-left on the canvas (D37, UI-33). It is one self-contained <svg>
// (colors from palette.ts, font set inline) so the PNG export can draw it as an image.
export default function GraphLegend({ settings, svgRef }: GraphLegendProps) {
    const sampleShape = settings.node_styles.transaction.shape;
    const sampleFill = palette[settings.node_styles.transaction.color];
    const rows = DOCUMENT_TYPES.length + 3; // the types, incomplete, important node, important edge
    const height = PAD * 2 + rows * ROW;
    const rowY = (i: number) => PAD + i * ROW;
    const textY = (i: number) => rowY(i) + CHIP / 2 + 4;
    const label = (i: number, text: string) => (
        <text x={PAD + CHIP + 10} y={textY(i)} fill={textOnLight} style={{ font: FONT }}>
            {text}
        </text>
    );

    return (
        <svg
            ref={svgRef}
            xmlns="http://www.w3.org/2000/svg"
            className="graph-legend"
            width={WIDTH}
            height={height}
            viewBox={`0 0 ${WIDTH} ${height}`}
            role="img"
            aria-label="Legend"
        >
            <rect x={0.5} y={0.5} width={WIDTH - 1} height={height - 1} fill={palette.mist} stroke={palette.ink} />

            {DOCUMENT_TYPES.map((type, i) => (
                <g key={type}>
                    <NodeShapeSvg
                        shape={settings.node_styles[type].shape}
                        x={PAD}
                        y={rowY(i)}
                        size={CHIP}
                        fill={palette[settings.node_styles[type].color]}
                        stroke={palette.ink}
                        strokeWidth={2}
                    />
                    {label(i, DOCUMENT_TYPE_LABELS[type])}
                </g>
            ))}

            {/* Incomplete: 75% opacity and a dashed border (D9). */}
            <NodeShapeSvg
                shape={sampleShape}
                x={PAD}
                y={rowY(4)}
                size={CHIP}
                fill={sampleFill}
                stroke={palette.ink}
                strokeWidth={2}
                strokeDasharray="3 2"
                opacity={0.75}
            />
            {label(4, "Incomplete")}

            {/* Important node: a double ink border (D31), drawn as a wide ink line with a mist gap. */}
            <NodeShapeSvg shape={sampleShape} x={PAD} y={rowY(5)} size={CHIP} fill={sampleFill} stroke={palette.ink} strokeWidth={5} />
            <NodeShapeSvg shape={sampleShape} x={PAD} y={rowY(5)} size={CHIP} fill="none" stroke={palette.mist} strokeWidth={1.5} />
            {label(5, "Important")}

            {/* Important connection: a 4px line in the settings color (D31, D27). */}
            <line
                x1={PAD}
                y1={rowY(6) + CHIP / 2}
                x2={PAD + CHIP}
                y2={rowY(6) + CHIP / 2}
                stroke={palette[settings.important_edge_color]}
                strokeWidth={4}
            />
            {label(6, "Important connection")}
        </svg>
    );
}
