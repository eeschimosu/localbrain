import { useMemo } from "react";
import type { GraphData } from "../types.ts";

interface Props {
  graph: GraphData;
  selectedPath: string | null;
  onSelect: (path: string) => void;
}

const SCOPE_COLOR: Record<string, string> = {
  wiki: "#F5F4EF",
  memory: "#38BDF8",
  tasks: "#34D399",
  gaps: "#F59E0B",
};

export function GraphCanvas({ graph, selectedPath, onSelect }: Props) {
  const layout = useMemo(() => {
    const width = 920;
    const height = 460;
    const cx = width / 2;
    const cy = height / 2;
    const n = Math.max(1, graph.nodes.length);

    const positions = new Map<string, { x: number; y: number }>();
    graph.nodes.forEach((node, idx) => {
      const ring = node.scope === "wiki" ? 0.62 : 0.86;
      const angle = (idx / n) * Math.PI * 2 - Math.PI / 2;
      const rx = width * 0.42 * ring;
      const ry = height * 0.4 * ring;
      positions.set(node.id, {
        x: Math.round(cx + Math.cos(angle) * rx),
        y: Math.round(cy + Math.sin(angle) * ry),
      });
    });

    return { width, height, positions };
  }, [graph]);

  return (
    <div className="panel-container">
      <div className="panel-header">
        <h1>Wikilink and supersession graph</h1>
        <span className="mono muted-copy small-copy">
          {graph.nodes.length} notes · {graph.edges.length} edges (click or press Enter on any node)
        </span>
      </div>

      <div className="graph-legend" aria-label="Graph legend">
        <span>
          <i className="legend-dot" style={{ background: SCOPE_COLOR.wiki }} />
          Wiki
        </span>
        <span>
          <i className="legend-dot" style={{ background: SCOPE_COLOR.memory }} />
          Memory
        </span>
        <span>
          <i className="legend-dot" style={{ background: SCOPE_COLOR.tasks }} />
          Tasks
        </span>
        <span>
          <i className="legend-dot" style={{ background: "#E8471E" }} />
          Selected / Supersedes
        </span>
        <span>
          <i className="legend-dot" style={{ background: "#647084" }} />
          Superseded
        </span>
      </div>

      <div className="graph-stage">
        <svg
          className="graph-svg"
          viewBox={`0 0 ${layout.width} ${layout.height}`}
          role="group"
          aria-label="Interactive LocalBrain knowledge graph"
        >
          <defs>
            <marker
              id="arrow-sup"
              viewBox="0 0 10 10"
              refX="20"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#E8471E" />
            </marker>
          </defs>

          {graph.edges.map((edge) => {
            const from = layout.positions.get(edge.source);
            const to = layout.positions.get(edge.target);
            if (!from || !to) return null;
            const isSup = edge.kind === "supersedes";
            return (
              <line
                key={`${edge.source}->${edge.target}-${edge.kind}`}
                x1={from.x}
                y1={from.y}
                x2={to.x}
                y2={to.y}
                stroke={isSup ? "#E8471E" : "#4A5568"}
                strokeWidth={isSup ? 2.2 : 1.3}
                strokeDasharray={isSup ? "6 4" : undefined}
                markerEnd={isSup ? "url(#arrow-sup)" : undefined}
              />
            );
          })}

          {graph.nodes.map((node, idx) => {
            const pos = layout.positions.get(node.id);
            if (!pos) return null;
            const isSelected = node.id === selectedPath;
            const color = node.superseded_by ? "#647084" : (SCOPE_COLOR[node.scope] ?? "#F5F4EF");
            const rawLabel = node.id.split("/").pop()?.replace(/\.md$/, "") ?? node.id;
            const shortLabel = rawLabel.length > 22 ? `${rawLabel.slice(0, 20)}..` : rawLabel;
            const labelY = pos.y < layout.height / 2 ? -15 : idx % 2 === 0 ? 22 : -15;

            return (
              <g
                key={node.id}
                className="graph-node"
                transform={`translate(${pos.x}, ${pos.y})`}
                role="button"
                tabIndex={0}
                aria-label={`Open ${node.title} (${node.scope}${node.superseded_by ? ", superseded" : ""})`}
                onClick={() => onSelect(node.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelect(node.id);
                  }
                }}
              >
                <circle
                  r={isSelected ? 11 : 8}
                  fill={isSelected ? "#E8471E" : color}
                  stroke={isSelected ? "#F5F4EF" : "#0E1116"}
                  strokeWidth={2.5}
                />
                <text
                  y={labelY}
                  textAnchor="middle"
                  fill={isSelected ? "#FFFFFF" : "#D5DBE6"}
                  fontSize="12"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {shortLabel}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
