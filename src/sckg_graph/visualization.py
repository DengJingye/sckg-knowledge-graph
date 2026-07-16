"""Zero-dependency interactive HTML visualization for a graph snapshot."""

from __future__ import annotations

import html
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

from .models import KGEdgeRecord, KGNodeRecord


NODE_COLORS = {
    "Tool": "#367BF5",
    "Task": "#18A999",
    "Category": "#9B5DE5",
    "Modality": "#4CB963",
    "Publication": "#F59E0B",
    "Benchmark": "#EF476F",
    "Source": "#D97706",
    "SourceChunk": "#FBBF24",
    "ToolContract": "#7C5CFC",
    "Environment": "#64748B",
    "Dataset": "#06B6D4",
    "Evaluation": "#E11D48",
    "Language": "#0F9D8B",
    "RuntimePlatform": "#8B6F47",
    "Hardware": "#475569",
    "Resolution": "#14B8A6",
    "AlgorithmFamily": "#C05BA5",
}

LAYER_LABELS = {
    "trusted_core": "可信核心",
    "execution_verified": "执行已验证",
    "retrieval_only": "仅检索",
    "frozen": "已冻结",
    "quarantined": "已隔离",
}


def render_snapshot_html(
    graph_dir: Path,
    output: Path,
    *,
    node_types: Iterable[str] | None = None,
    max_nodes: int = 300,
) -> Path:
    """Render a self-contained, searchable SVG knowledge-graph workspace."""
    graph_dir = Path(graph_dir)
    output = Path(output)
    allowed = set(node_types or [])
    nodes = [KGNodeRecord.model_validate(row) for row in _read_jsonl(graph_dir / "nodes.jsonl")]
    edges = [KGEdgeRecord.model_validate(row) for row in _read_jsonl(graph_dir / "edges.jsonl")]
    if allowed:
        nodes = [node for node in nodes if node.node_type in allowed]

    degree: defaultdict[str, int] = defaultdict(int)
    for edge in edges:
        degree[edge.source_id] += 1
        degree[edge.target_id] += 1
    total_nodes = len(nodes)
    nodes = sorted(
        nodes,
        key=lambda item: (-degree[item.node_id], item.node_type, item.label.casefold()),
    )[: max(1, max_nodes)]
    visible = {node.node_id for node in nodes}
    edges = [edge for edge in edges if edge.source_id in visible and edge.target_id in visible]
    positions = _cluster_positions(nodes)

    payload = {
        "nodes": [
            {
                "id": node.node_id,
                "type": node.node_type,
                "label": node.label,
                "properties": node.properties,
                "governance": node.governance.model_dump(mode="json"),
                "degree": degree[node.node_id],
                "x": round(positions[node.node_id][0], 2),
                "y": round(positions[node.node_id][1], 2),
            }
            for node in nodes
        ],
        "edges": [
            {
                "id": edge.edge_id,
                "source": edge.source_id,
                "target": edge.target_id,
                "relation": edge.relation,
                "properties": edge.properties,
                "governance": edge.governance.model_dump(mode="json"),
            }
            for edge in edges
        ],
        "summary": {
            "totalNodes": total_nodes,
            "renderedNodes": len(nodes),
            "renderedEdges": len(edges),
            "truncated": total_nodes > len(nodes),
        },
    }
    payload_json = _safe_script_json(payload)
    node_counts = Counter(node.node_type for node in nodes)
    layer_counts = Counter(node.governance.layer for node in nodes)
    type_controls = "".join(
        _filter_button(
            value=node_type,
            label=node_type,
            count=node_counts[node_type],
            color=NODE_COLORS.get(node_type, "#94A3B8"),
            kind="type",
        )
        for node_type in sorted(node_counts)
    )
    layer_controls = "".join(
        _filter_button(
            value=layer,
            label=LAYER_LABELS.get(layer, layer),
            count=layer_counts[layer],
            color=_layer_color(layer),
            kind="layer",
        )
        for layer in LAYER_LABELS
        if layer_counts[layer]
    )
    truncation_note = (
        f"已按连接度展示前 {len(nodes)} / {total_nodes} 个节点"
        if total_nodes > len(nodes)
        else f"当前快照共 {len(nodes)} 个节点"
    )

    document = _HTML_TEMPLATE
    document = document.replace("__PAYLOAD__", payload_json)
    document = document.replace("__TYPE_CONTROLS__", type_controls)
    document = document.replace("__LAYER_CONTROLS__", layer_controls)
    document = document.replace("__NODE_COUNT__", str(len(nodes)))
    document = document.replace("__EDGE_COUNT__", str(len(edges)))
    document = document.replace("__TRUNCATION_NOTE__", html.escape(truncation_note))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8")
    return output


def _cluster_positions(nodes: list[KGNodeRecord]) -> dict[str, tuple[float, float]]:
    """Place node types in deterministic clusters around a shared centre."""
    groups: dict[str, list[KGNodeRecord]] = defaultdict(list)
    for node in nodes:
        groups[node.node_type].append(node)
    positions: dict[str, tuple[float, float]] = {}
    ordered_types = sorted(groups)
    type_count = max(1, len(ordered_types))
    for group_index, node_type in enumerate(ordered_types):
        centre_angle = -math.pi / 2 + 2 * math.pi * group_index / type_count
        centre_radius = 240 if type_count > 1 else 0
        centre_x = 600 + centre_radius * math.cos(centre_angle)
        centre_y = 390 + centre_radius * 0.72 * math.sin(centre_angle)
        group = sorted(groups[node_type], key=lambda item: item.label.casefold())
        for index, node in enumerate(group):
            ring = int(math.sqrt(index))
            ring_start = ring * ring
            ring_size = max(1, (ring + 1) * (ring + 1) - ring_start)
            local_angle = 2 * math.pi * (index - ring_start) / ring_size + group_index * 0.41
            local_radius = 20 + ring * 30
            positions[node.node_id] = (
                centre_x + local_radius * math.cos(local_angle),
                centre_y + local_radius * math.sin(local_angle),
            )
    return positions


def _filter_button(*, value: str, label: str, count: int, color: str, kind: str) -> str:
    safe_value = html.escape(value, quote=True)
    safe_label = html.escape(label)
    return (
        f'<button class="filter-chip active" data-filter-kind="{kind}" '
        f'data-filter-value="{safe_value}" aria-pressed="true">'
        f'<i style="--chip-color:{color}"></i><span>{safe_label}</span><b>{count}</b></button>'
    )


def _layer_color(layer: str) -> str:
    return {
        "trusted_core": "#16A34A",
        "execution_verified": "#2563EB",
        "retrieval_only": "#64748B",
        "frozen": "#D97706",
        "quarantined": "#DC2626",
    }.get(layer, "#94A3B8")


def _safe_script_json(value: object) -> str:
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


_HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SCKG 知识图谱工作台</title>
<style>
:root{--bg:#F4F7FB;--panel:#FFFFFF;--ink:#172033;--muted:#657087;--line:#E3E8F0;--brand:#2457D6;--brand-soft:#EAF0FF;--shadow:0 12px 30px rgba(26,45,89,.08)}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font-family:Inter,"PingFang SC","Microsoft YaHei",system-ui,sans-serif;overflow:hidden}
button,input{font:inherit} button{color:inherit}.app{height:100vh;display:grid;grid-template-rows:72px minmax(0,1fr)}
header{display:flex;align-items:center;gap:22px;padding:0 22px;background:#12203F;color:white;border-bottom:1px solid rgba(255,255,255,.08)}
.brand{display:flex;align-items:center;gap:12px;min-width:280px}.logo{width:38px;height:38px;display:grid;place-items:center;border-radius:12px;background:linear-gradient(135deg,#63A3FF,#7656F5);font-weight:800;box-shadow:0 7px 18px rgba(76,111,238,.35)}
.brand h1{font-size:17px;margin:0}.brand p{font-size:11px;margin:3px 0 0;color:#AFC0E6}.header-stats{display:flex;gap:9px;margin-left:auto}.stat{padding:8px 12px;border:1px solid rgba(255,255,255,.12);border-radius:10px;background:rgba(255,255,255,.06);font-size:12px;color:#C8D5F0}.stat strong{display:block;color:white;font-size:16px;line-height:1.1}
.header-action{border:1px solid rgba(255,255,255,.18);background:transparent;color:white;border-radius:9px;padding:9px 13px;cursor:pointer}.header-action:hover{background:rgba(255,255,255,.09)}
.workspace{min-height:0;display:grid;grid-template-columns:260px minmax(420px,1fr) 320px;gap:12px;padding:12px}.workspace.inspector-hidden{grid-template-columns:260px minmax(420px,1fr)}.panel{min-height:0;background:var(--panel);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow)}
.sidebar{padding:17px;overflow:auto}.section{padding-bottom:18px;margin-bottom:18px;border-bottom:1px solid var(--line)}.section:last-child{border-bottom:0;margin-bottom:0}.section-title{display:flex;justify-content:space-between;align-items:center;font-size:12px;font-weight:750;letter-spacing:.04em;color:#43506A;margin-bottom:10px}.section-title button{border:0;background:none;color:var(--brand);font-size:11px;cursor:pointer}
.search-wrap{position:relative}.search-wrap svg{position:absolute;left:11px;top:11px;color:#7A879E}.search-wrap input{width:100%;height:39px;padding:0 34px;border:1px solid #D8DFEA;border-radius:10px;background:#F9FBFE;outline:none}.search-wrap input:focus{border-color:#6C91ED;box-shadow:0 0 0 3px #E8EFFF}.clear-search{display:none;position:absolute;right:7px;top:7px;width:25px;height:25px;border:0;border-radius:7px;background:#E8EDF5;cursor:pointer}
.filter-list{display:grid;gap:6px}.filter-chip{display:grid;grid-template-columns:9px minmax(0,1fr) auto;align-items:center;gap:8px;width:100%;border:1px solid transparent;border-radius:8px;padding:7px 8px;background:transparent;text-align:left;cursor:pointer;color:#49556D}.filter-chip:hover{background:#F4F7FC}.filter-chip:not(.active){opacity:.42}.filter-chip i{width:8px;height:8px;border-radius:50%;background:var(--chip-color)}.filter-chip span{overflow:hidden;text-overflow:ellipsis}.filter-chip b{font-size:10px;color:#7C879B;background:#EEF2F7;border-radius:8px;padding:2px 6px}
.range-row{display:flex;align-items:center;gap:9px}.range-row input{width:100%;accent-color:var(--brand)}.range-value{min-width:34px;text-align:right;font-weight:700;color:var(--brand)}.hint{font-size:11px;line-height:1.55;color:#7B879B;margin:9px 0 0}
.graph-panel{position:relative;overflow:hidden;display:grid;grid-template-rows:48px minmax(0,1fr) 30px}.graph-toolbar{z-index:3;display:flex;align-items:center;gap:8px;padding:0 13px;border-bottom:1px solid var(--line)}.tool-button{border:1px solid #D7DEEA;background:white;border-radius:8px;padding:7px 9px;cursor:pointer;font-size:12px}.tool-button:hover,.tool-button.active{border-color:#87A4E8;background:var(--brand-soft);color:var(--brand)}.result-label{margin-left:auto;font-size:11px;color:var(--muted)}
.stage{position:relative;min-height:0;background-color:#FBFCFE;background-image:radial-gradient(#D8E0EC 1px,transparent 1px);background-size:22px 22px}.stage svg{width:100%;height:100%;display:block;touch-action:none;cursor:grab}.stage svg.panning{cursor:grabbing}.edge{stroke:#A5B1C3;stroke-width:1.1;stroke-opacity:.32;vector-effect:non-scaling-stroke}.edge.selected{stroke:#3E6FDF;stroke-opacity:.9;stroke-width:2}.node{cursor:pointer}.node circle{stroke:white;stroke-width:2;filter:drop-shadow(0 2px 3px rgba(36,48,71,.16));vector-effect:non-scaling-stroke}.node text{font-size:11px;font-weight:650;fill:#2D374C;text-anchor:middle;paint-order:stroke;stroke:#FFF;stroke-width:3px;stroke-linejoin:round;pointer-events:none}.node.context{opacity:.42}.node.match circle{stroke:#111827;stroke-width:3}.node.selected circle{stroke:#142044;stroke-width:4}.node:hover circle{stroke:#172033;stroke-width:3}
.empty{display:none;position:absolute;inset:0;place-items:center;color:var(--muted);font-size:13px;pointer-events:none}.graph-foot{display:flex;align-items:center;justify-content:space-between;padding:0 12px;border-top:1px solid var(--line);font-size:10px;color:#7B8798;background:white}.keyboard{display:flex;gap:10px}.keyboard span{white-space:nowrap}
.inspector{overflow:auto}.inspector.collapsed{display:none}.inspector-head{padding:16px 17px;border-bottom:1px solid var(--line)}.inspector-head span{display:block;color:var(--brand);font-size:10px;font-weight:750;letter-spacing:.1em;text-transform:uppercase}.inspector-head h2{font-size:17px;margin:5px 0 2px;word-break:break-word}.inspector-head p{font-size:11px;color:var(--muted);margin:0;word-break:break-all}.inspector-body{padding:16px 17px}.overview-card{padding:13px;border-radius:11px;background:linear-gradient(145deg,#F0F5FF,#F8F5FF);border:1px solid #DFE6F8}.overview-card strong{display:block;font-size:13px;margin-bottom:5px}.overview-card p{margin:0;color:#627089;font-size:11px;line-height:1.6}.meta-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:14px 0}.meta{padding:10px;border:1px solid var(--line);border-radius:9px}.meta span{display:block;font-size:10px;color:var(--muted)}.meta strong{display:block;font-size:13px;margin-top:4px;word-break:break-word}.detail-section{margin-top:17px}.detail-section h3{font-size:11px;color:#69758C;text-transform:uppercase;letter-spacing:.08em;margin:0 0 8px}.json-view{margin:0;padding:10px;border-radius:9px;background:#F6F8FB;border:1px solid #E5E9F0;white-space:pre-wrap;word-break:break-word;font-size:10px;line-height:1.55;max-height:220px;overflow:auto}.connection-list{display:grid;gap:6px}.connection{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:7px;width:100%;padding:8px 9px;border:1px solid var(--line);border-radius:8px;background:white;text-align:left;cursor:pointer}.connection:hover{border-color:#8FA9E6;background:#F8FAFF}.connection span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.connection small{color:#788499;font-size:9px}.copy{margin-top:8px;width:100%;border:1px solid #D8DFEA;background:white;border-radius:8px;padding:8px;cursor:pointer;font-size:11px}.copy:hover{background:#F5F8FE}.badge{display:inline-flex;align-items:center;border-radius:12px;padding:3px 7px;background:#EDF2FA;color:#506079;font-size:10px;font-weight:700}
@media(max-width:1050px){.workspace{grid-template-columns:230px minmax(360px,1fr)}.inspector{position:absolute;right:12px;top:84px;bottom:12px;width:310px;z-index:6;box-shadow:-12px 0 30px rgba(20,35,70,.12)}.inspector.collapsed{display:none}}
@media(max-width:760px){body{overflow:auto}.app{height:auto;min-height:100vh}.workspace,.workspace.inspector-hidden{grid-template-columns:1fr}.sidebar{max-height:none}.graph-panel{height:70vh}.inspector{position:static;width:auto}.header-stats{display:none}.brand{min-width:0}.workspace{padding:8px}.keyboard{display:none}}
</style>
</head>
<body>
<div class="app">
  <header>
    <div class="brand"><div class="logo">KG</div><div><h1>SCKG 知识图谱工作台</h1><p>Evidence-governed single-cell software graph</p></div></div>
    <div class="header-stats"><div class="stat"><strong>__NODE_COUNT__</strong>节点</div><div class="stat"><strong>__EDGE_COUNT__</strong>关系</div></div>
    <button class="header-action" id="resetAll">重置视图</button>
  </header>
  <div class="workspace" id="workspace">
    <aside class="panel sidebar">
      <div class="section"><div class="section-title"><span>搜索节点</span></div><div class="search-wrap">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
        <input id="searchInput" type="search" placeholder="名称、ID 或属性…" autocomplete="off"><button class="clear-search" id="clearSearch">×</button>
      </div><p class="hint">搜索结果会保留一跳邻居作为关系上下文。</p></div>
      <div class="section"><div class="section-title"><span>节点类型</span><button data-toggle-all="type">全部切换</button></div><div class="filter-list">__TYPE_CONTROLS__</div></div>
      <div class="section"><div class="section-title"><span>治理层</span><button data-toggle-all="layer">全部切换</button></div><div class="filter-list">__LAYER_CONTROLS__</div></div>
      <div class="section"><div class="section-title"><span>最大显示节点</span></div><div class="range-row"><input id="nodeLimit" type="range" min="0" max="__NODE_COUNT__" value="__NODE_COUNT__"><span class="range-value" id="nodeLimitValue">__NODE_COUNT__</span></div><p class="hint">__TRUNCATION_NOTE__。可通过命令行 <code>--max-nodes</code> 调整上限。</p></div>
    </aside>
    <main class="panel graph-panel">
      <div class="graph-toolbar"><button class="tool-button active" id="toggleEdges">显示关系</button><button class="tool-button" id="fitView">适配画布</button><button class="tool-button" id="toggleInspector">节点详情</button><span class="result-label" id="resultLabel"></span></div>
      <div class="stage" id="stage"><svg id="graphSvg" viewBox="0 0 1200 780" role="img" aria-label="SCKG knowledge graph" tabindex="0"><g id="viewport"><g id="edgeLayer"></g><g id="nodeLayer"></g></g></svg><div class="empty" id="emptyState">没有符合当前筛选条件的节点</div></div>
      <div class="graph-foot"><span>单击节点查看证据与关系</span><div class="keyboard"><span>滚轮：缩放</span><span>拖动画布：平移</span><span>拖动节点：调整布局</span></div></div>
    </main>
    <aside class="panel inspector" id="inspector"><div id="inspectorContent"></div></aside>
  </div>
</div>
<script id="graphData" type="application/json">__PAYLOAD__</script>
<script>
(() => {
  const data = JSON.parse(document.getElementById('graphData').textContent);
  const svgNS = 'http://www.w3.org/2000/svg';
  const nodeById = new Map(data.nodes.map(node => [node.id, node]));
  const edgeById = new Map(data.edges.map(edge => [edge.id, edge]));
  const neighbors = new Map(data.nodes.map(node => [node.id, []]));
  data.edges.forEach(edge => { if(neighbors.has(edge.source) && neighbors.has(edge.target)){neighbors.get(edge.source).push({edge,node:nodeById.get(edge.target)});neighbors.get(edge.target).push({edge,node:nodeById.get(edge.source)});} });
  const state = {
    activeTypes:new Set(data.nodes.map(node => node.type)), activeLayers:new Set(data.nodes.map(node => node.governance.layer)),
    query:'', limit:data.nodes.length, showEdges:true, selected:null, transform:{x:0,y:0,k:1}, visibleIds:new Set(), matchIds:new Set(), drag:null, pan:null
  };
  const byId = id => document.getElementById(id);
  const viewport = byId('viewport'), edgeLayer = byId('edgeLayer'), nodeLayer = byId('nodeLayer'), svg = byId('graphSvg');
  const colors = __NODE_COLORS__;
  const layerLabels = __LAYER_LABELS__;
  function searchable(node){return [node.label,node.id,node.type,JSON.stringify(node.properties),JSON.stringify(node.governance)].join(' ').toLowerCase();}
  function filteredNodes(){
    let base=data.nodes.filter(node=>state.activeTypes.has(node.type)&&state.activeLayers.has(node.governance.layer));
    state.matchIds=new Set();
    if(state.query){base.forEach(node=>{if(searchable(node).includes(state.query))state.matchIds.add(node.id);});const context=new Set(state.matchIds);state.matchIds.forEach(id=>(neighbors.get(id)||[]).forEach(item=>context.add(item.node.id)));base=base.filter(node=>context.has(node.id));}
    base.sort((a,b)=>(state.matchIds.has(b.id)-state.matchIds.has(a.id))||b.degree-a.degree||a.label.localeCompare(b.label));
    return base.slice(0,state.limit);
  }
  function render(){
    const nodes=filteredNodes();state.visibleIds=new Set(nodes.map(node=>node.id));const edges=data.edges.filter(edge=>state.visibleIds.has(edge.source)&&state.visibleIds.has(edge.target));
    edgeLayer.replaceChildren();nodeLayer.replaceChildren();
    if(state.showEdges)edges.forEach(edge=>{const line=document.createElementNS(svgNS,'line');line.classList.add('edge');line.dataset.edgeId=edge.id;line.setAttribute('x1',nodeById.get(edge.source).x);line.setAttribute('y1',nodeById.get(edge.source).y);line.setAttribute('x2',nodeById.get(edge.target).x);line.setAttribute('y2',nodeById.get(edge.target).y);const title=document.createElementNS(svgNS,'title');title.textContent=`${edge.relation} · ${edge.governance.layer}`;line.appendChild(title);edgeLayer.appendChild(line);});
    nodes.forEach(node=>{const group=document.createElementNS(svgNS,'g');group.classList.add('node');if(state.query&&!state.matchIds.has(node.id))group.classList.add('context');if(state.matchIds.has(node.id))group.classList.add('match');if(state.selected===node.id)group.classList.add('selected');group.dataset.nodeId=node.id;group.setAttribute('transform',`translate(${node.x} ${node.y})`);const circle=document.createElementNS(svgNS,'circle');circle.setAttribute('r',Math.min(17,7.5+1.5*Math.sqrt(node.degree+1)));circle.setAttribute('fill',colors[node.type]||'#94A3B8');const label=document.createElementNS(svgNS,'text');label.setAttribute('y',-Math.min(17,7.5+1.5*Math.sqrt(node.degree+1))-7);label.textContent=node.label.length>28?node.label.slice(0,27)+'…':node.label;const title=document.createElementNS(svgNS,'title');title.textContent=`${node.label} (${node.type})`;group.append(circle,label,title);group.addEventListener('pointerdown',event=>startNodeDrag(event,node));group.addEventListener('click',event=>{event.stopPropagation();selectNode(node.id);});nodeLayer.appendChild(group);});
    byId('emptyState').style.display=nodes.length?'none':'grid';byId('resultLabel').textContent=state.query?`${state.matchIds.size} 个匹配 · ${nodes.length} 个上下文节点`:`显示 ${nodes.length} 个节点 · ${edges.length} 条关系`;
    if(state.selected&&!state.visibleIds.has(state.selected)){state.selected=null;}renderInspector();highlightSelection();
  }
  function selectNode(id){state.selected=id;renderInspector();render();}
  function highlightSelection(){const selected=state.selected;edgeLayer.querySelectorAll('.edge').forEach(line=>{const edge=edgeById.get(line.dataset.edgeId);line.classList.toggle('selected',!!selected&&(edge.source===selected||edge.target===selected));});}
  function renderInspector(){
    const root=byId('inspectorContent');const node=state.selected?nodeById.get(state.selected):null;
    if(!node){root.innerHTML=`<div class="inspector-head"><span>Graph overview</span><h2>图谱概览</h2><p>选择节点后查看详细信息</p></div><div class="inspector-body"><div class="overview-card"><strong>可审计的关系浏览</strong><p>节点颜色代表实体类型，筛选条件不会改变原始快照。点击任一节点即可检查治理层、来源属性和相邻关系。</p></div><div class="meta-grid"><div class="meta"><span>当前节点</span><strong>${state.visibleIds.size}</strong></div><div class="meta"><span>快照关系</span><strong>${data.edges.length}</strong></div><div class="meta"><span>实体类型</span><strong>${state.activeTypes.size}</strong></div><div class="meta"><span>治理层</span><strong>${state.activeLayers.size}</strong></div></div></div>`;return;}
    const links=(neighbors.get(node.id)||[]).filter(item=>state.visibleIds.has(item.node.id)).sort((a,b)=>a.node.label.localeCompare(b.node.label));
    root.innerHTML='';const head=document.createElement('div');head.className='inspector-head';head.innerHTML=`<span>${escapeHTML(node.type)}</span><h2>${escapeHTML(node.label)}</h2><p>${escapeHTML(node.id)}</p>`;root.appendChild(head);
    const body=document.createElement('div');body.className='inspector-body';body.innerHTML=`<div class="meta-grid"><div class="meta"><span>治理层</span><strong>${escapeHTML(layerLabels[node.governance.layer]||node.governance.layer)}</strong></div><div class="meta"><span>连接数</span><strong>${node.degree}</strong></div></div><div class="detail-section"><h3>治理信息</h3><pre class="json-view">${escapeHTML(JSON.stringify(node.governance,null,2))}</pre></div><div class="detail-section"><h3>节点属性</h3><pre class="json-view">${escapeHTML(JSON.stringify(node.properties,null,2))}</pre></div><div class="detail-section"><h3>当前可见关系 · ${links.length}</h3><div class="connection-list" id="connectionList"></div></div><button class="copy" id="copyNodeId">复制节点 ID</button>`;root.appendChild(body);
    const list=body.querySelector('#connectionList');links.slice(0,40).forEach(item=>{const button=document.createElement('button');button.className='connection';button.innerHTML=`<span>${escapeHTML(item.node.label)}</span><small>${escapeHTML(item.edge.relation)}</small>`;button.addEventListener('click',()=>selectNode(item.node.id));list.appendChild(button);});
    body.querySelector('#copyNodeId').addEventListener('click',async event=>{try{await navigator.clipboard.writeText(node.id);event.currentTarget.textContent='已复制';}catch(_){event.currentTarget.textContent=node.id;}});
  }
  function escapeHTML(value){return String(value).replace(/[&<>'"]/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));}
  function applyTransform(){viewport.setAttribute('transform',`translate(${state.transform.x} ${state.transform.y}) scale(${state.transform.k})`);}
  function fitView(){const nodes=[...state.visibleIds].map(id=>nodeById.get(id)).filter(Boolean);if(!nodes.length){state.transform={x:0,y:0,k:1};applyTransform();return;}const xs=nodes.map(node=>node.x),ys=nodes.map(node=>node.y);const minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys);const width=Math.max(80,maxX-minX),height=Math.max(80,maxY-minY);const k=Math.min(1.5,1080/width,660/height);state.transform={x:600-(minX+maxX)*k/2,y:390-(minY+maxY)*k/2,k};applyTransform();}
  function startNodeDrag(event,node){event.stopPropagation();svg.setPointerCapture(event.pointerId);state.drag={id:node.id,pointerId:event.pointerId};}
  svg.addEventListener('pointerdown',event=>{if(event.target===svg||event.target.parentNode===viewport){svg.setPointerCapture(event.pointerId);state.pan={x:event.clientX,y:event.clientY,tx:state.transform.x,ty:state.transform.y,pointerId:event.pointerId};svg.classList.add('panning');state.selected=null;renderInspector();render();}});
  svg.addEventListener('pointermove',event=>{if(state.drag){const rect=svg.getBoundingClientRect();const point={x:(event.clientX-rect.left)*1200/rect.width,y:(event.clientY-rect.top)*780/rect.height};const node=nodeById.get(state.drag.id);node.x=(point.x-state.transform.x)/state.transform.k;node.y=(point.y-state.transform.y)/state.transform.k;render();}else if(state.pan){const rect=svg.getBoundingClientRect();state.transform.x=state.pan.tx+(event.clientX-state.pan.x)*1200/rect.width;state.transform.y=state.pan.ty+(event.clientY-state.pan.y)*780/rect.height;applyTransform();}});
  svg.addEventListener('pointerup',()=>{state.drag=null;state.pan=null;svg.classList.remove('panning');});
  svg.addEventListener('wheel',event=>{event.preventDefault();const rect=svg.getBoundingClientRect();const px=(event.clientX-rect.left)*1200/rect.width,py=(event.clientY-rect.top)*780/rect.height;const old=state.transform.k,next=Math.max(.25,Math.min(4,old*(event.deltaY<0?1.12:.89)));state.transform.x=px-(px-state.transform.x)*next/old;state.transform.y=py-(py-state.transform.y)*next/old;state.transform.k=next;applyTransform();},{passive:false});
  document.querySelectorAll('.filter-chip').forEach(button=>button.addEventListener('click',()=>{const set=button.dataset.filterKind==='type'?state.activeTypes:state.activeLayers;const value=button.dataset.filterValue;set.has(value)?set.delete(value):set.add(value);button.classList.toggle('active',set.has(value));button.setAttribute('aria-pressed',String(set.has(value)));render();}));
  document.querySelectorAll('[data-toggle-all]').forEach(button=>button.addEventListener('click',()=>{const kind=button.dataset.toggleAll;const buttons=[...document.querySelectorAll(`.filter-chip[data-filter-kind="${kind}"]`)];const set=kind==='type'?state.activeTypes:state.activeLayers;const allOn=buttons.every(item=>set.has(item.dataset.filterValue));buttons.forEach(item=>{allOn?set.delete(item.dataset.filterValue):set.add(item.dataset.filterValue);item.classList.toggle('active',!allOn);item.setAttribute('aria-pressed',String(!allOn));});render();}));
  byId('searchInput').addEventListener('input',event=>{state.query=event.target.value.trim().toLowerCase();byId('clearSearch').style.display=state.query?'block':'none';render();});
  byId('clearSearch').addEventListener('click',()=>{byId('searchInput').value='';state.query='';byId('clearSearch').style.display='none';render();});
  byId('nodeLimit').addEventListener('input',event=>{state.limit=Number(event.target.value);byId('nodeLimitValue').textContent=state.limit;render();});
  byId('toggleEdges').addEventListener('click',event=>{state.showEdges=!state.showEdges;event.currentTarget.classList.toggle('active',state.showEdges);event.currentTarget.textContent=state.showEdges?'显示关系':'隐藏关系';render();});
  byId('fitView').addEventListener('click',fitView);byId('toggleInspector').addEventListener('click',()=>{byId('inspector').classList.toggle('collapsed');byId('workspace').classList.toggle('inspector-hidden',byId('inspector').classList.contains('collapsed'));});
  byId('resetAll').addEventListener('click',()=>{state.activeTypes=new Set(data.nodes.map(node=>node.type));state.activeLayers=new Set(data.nodes.map(node=>node.governance.layer));state.query='';state.limit=data.nodes.length;state.selected=null;state.showEdges=true;document.querySelectorAll('.filter-chip').forEach(item=>{item.classList.add('active');item.setAttribute('aria-pressed','true');});byId('searchInput').value='';byId('clearSearch').style.display='none';byId('nodeLimit').value=state.limit;byId('nodeLimitValue').textContent=state.limit;byId('toggleEdges').classList.add('active');byId('toggleEdges').textContent='显示关系';render();fitView();});
  render();fitView();
})();
</script>
</body>
</html>
""".replace("__NODE_COLORS__", json.dumps(NODE_COLORS, ensure_ascii=False)).replace(
    "__LAYER_LABELS__", json.dumps(LAYER_LABELS, ensure_ascii=False)
)
