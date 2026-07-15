"""Zero-dependency interactive HTML visualization for a graph snapshot."""

from __future__ import annotations

import html
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from .models import KGEdgeRecord, KGNodeRecord


NODE_COLORS = {
    "Tool": "#3775BA",
    "Task": "#42949E",
    "Category": "#9A4D8E",
    "Modality": "#6FAE75",
    "Publication": "#D9913D",
    "Benchmark": "#B64342",
    "ToolContract": "#6B5CA5",
    "Environment": "#767676",
    "Language": "#5C8D89",
    "RuntimePlatform": "#8C7A5B",
    "AlgorithmFamily": "#C071A5",
}


def render_snapshot_html(
    graph_dir: Path,
    output: Path,
    *,
    node_types: Iterable[str] | None = None,
    max_nodes: int = 300,
) -> Path:
    """Render a standalone SVG explorer with clickable node details."""
    graph_dir = Path(graph_dir)
    output = Path(output)
    allowed = set(node_types or [])
    nodes = [KGNodeRecord.model_validate(row) for row in _read_jsonl(graph_dir / "nodes.jsonl")]
    edges = [KGEdgeRecord.model_validate(row) for row in _read_jsonl(graph_dir / "edges.jsonl")]
    if allowed:
        nodes = [node for node in nodes if node.node_type in allowed]

    degree = defaultdict(int)
    for edge in edges:
        degree[edge.source_id] += 1
        degree[edge.target_id] += 1
    nodes = sorted(nodes, key=lambda item: (-degree[item.node_id], item.label.casefold()))[:max_nodes]
    visible = {node.node_id for node in nodes}
    edges = [edge for edge in edges if edge.source_id in visible and edge.target_id in visible]
    positions = _radial_positions(nodes)
    canvas = 1200
    margin = 90

    def sx(value: float) -> float:
        return margin + (value + 1) * (canvas - 2 * margin) / 2

    lines = []
    for edge in edges:
        x0, y0 = positions[edge.source_id]
        x1, y1 = positions[edge.target_id]
        title = html.escape(f"{edge.relation} | {edge.governance.layer}")
        lines.append(
            f'<line x1="{sx(x0):.1f}" y1="{sx(y0):.1f}" x2="{sx(x1):.1f}" '
            f'y2="{sx(y1):.1f}" class="edge"><title>{title}</title></line>'
        )

    circles = []
    for node in nodes:
        x, y = positions[node.node_id]
        radius = min(16.0, 7.5 + 1.4 * math.sqrt(degree[node.node_id] + 1))
        payload = html.escape(
            json.dumps(
                {
                    "node_id": node.node_id,
                    "node_type": node.node_type,
                    "label": node.label,
                    "governance": node.governance.model_dump(mode="json"),
                    "properties": node.properties,
                },
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
            quote=True,
        )
        label = html.escape(_short(node.label))
        circles.append(
            f'<g class="node" data-detail="{payload}" onclick="showDetail(this)">'
            f'<circle cx="{sx(x):.1f}" cy="{sx(y):.1f}" r="{radius:.1f}" '
            f'fill="{NODE_COLORS.get(node.node_type, "#A8A8A8")}" />'
            f'<text x="{sx(x):.1f}" y="{sx(y) - radius - 5:.1f}">{label}</text>'
            f'<title>{html.escape(node.label)} ({node.node_type})</title></g>'
        )

    legend = "".join(
        f'<span><i style="background:{NODE_COLORS.get(kind, "#A8A8A8")}"></i>{html.escape(kind)}</span>'
        for kind in sorted({node.node_type for node in nodes})
    )
    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>SCKG knowledge graph</title>
<style>
body{{margin:0;font-family:Arial,sans-serif;color:#272727;background:#f7f8fa}}
header{{padding:16px 22px;background:white;border-bottom:1px solid #ddd}}
h1{{font-size:20px;margin:0 0 8px}} .legend span{{margin-right:14px;font-size:12px}}
.legend i{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px}}
main{{display:grid;grid-template-columns:minmax(0,1fr) 340px;height:calc(100vh - 82px)}}
.stage{{overflow:auto;background:white}} svg{{width:100%;min-width:760px;height:100%}}
.edge{{stroke:#7d8490;stroke-opacity:.28;stroke-width:1}} .node{{cursor:pointer}}
.node circle{{stroke:white;stroke-width:1.2;opacity:.92}} .node:hover circle{{stroke:#111;stroke-width:2}}
.node text{{font-size:10px;text-anchor:middle;pointer-events:none;fill:#333}}
aside{{padding:16px;border-left:1px solid #ddd;overflow:auto;background:#fbfbfc}}
pre{{white-space:pre-wrap;word-break:break-word;font-size:11px;line-height:1.45}}
</style></head><body>
<header><h1>SCKG evidence-governed knowledge graph</h1><div class="legend">{legend}</div></header>
<main><div class="stage"><svg viewBox="0 0 {canvas} {canvas}" role="img" aria-label="Knowledge graph">
<g>{''.join(lines)}</g><g>{''.join(circles)}</g></svg></div>
<aside><strong>Node details</strong><p>Click a node to inspect its governance and properties.</p><pre id="detail"></pre></aside></main>
<script>function showDetail(el){{document.getElementById('detail').textContent=el.dataset.detail;}}</script>
</body></html>"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8")
    return output


def _radial_positions(nodes: list[KGNodeRecord]) -> dict[str, tuple[float, float]]:
    groups: dict[str, list[KGNodeRecord]] = defaultdict(list)
    for node in nodes:
        groups[node.node_type].append(node)
    positions: dict[str, tuple[float, float]] = {}
    ordered_types = sorted(groups)
    ring_count = max(1, len(ordered_types))
    for ring_index, node_type in enumerate(ordered_types, start=1):
        group = sorted(groups[node_type], key=lambda item: item.label.casefold())
        radius = 0.14 + 0.78 * ring_index / ring_count
        phase = ring_index * 0.37
        for index, node in enumerate(group):
            angle = phase + 2 * math.pi * index / max(1, len(group))
            positions[node.node_id] = (radius * math.cos(angle), radius * math.sin(angle))
    return positions


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _short(value: str, limit: int = 28) -> str:
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"
