# SCKG Knowledge Graph

SCKG Knowledge Graph 是从 SCKG-Agent 中独立抽取的单细胞组学软件知识图谱引擎。项目将工具目录、受审证据、执行契约和本体规则构造成确定性的 JSONL 图快照，并提供离线检索、路径解释、保守排序、交互式可视化和可选 Neo4j 导入。

项目默认不调用 LLM、不要求网络、不依赖原 SCKG-Agent 目录。内置数据是小型演示集，可替换为自己的工具目录和受审证据表。

## 设计重点

- **证据分层**：`trusted_core`、`execution_verified`、`retrieval_only`、`frozen`、`quarantined` 五级治理。
- **保守边界**：只有来源绑定的 `trusted_core` 记录可以成为推荐级证据。
- **确定性快照**：输出 `nodes.jsonl`、`edges.jsonl`、`quality_report.json` 和带 SHA-256 的 `manifest.json`。
- **离线优先**：本地 JSONL 是规范交换格式；Neo4j 只是可选部署后端。
- **非破坏导入**：Neo4j 使用独立 `KGv2Node` / `KG_V2_REL` 命名空间，不删除现有图数据。
- **可审计查询**：工具解释包含关系路径、治理层、来源引用和限制警告。

## 架构

```mermaid
flowchart LR
    A[工具目录 JSON/TSV] --> B[本体归一化]
    C[受审论文与基准 TSV] --> D[证据治理门]
    E[工具契约与环境 JSON] --> D
    B --> F[确定性图构建器]
    D --> F
    F --> G[JSONL 图快照]
    G --> H[离线搜索与解释]
    G --> I[任务-模态排序]
    G --> J[交互式 HTML]
    G --> K[Neo4j 影子导入]
```

## 快速开始

建议使用 Python 3.10+：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[all,dev]'
```

构建内置演示图：

```bash
sckg-graph build
```

检索节点：

```bash
sckg-graph search Scrublet --type Tool
```

解释工具的全部治理路径：

```bash
sckg-graph explain Scrublet
```

按任务和模态检索候选工具：

```bash
sckg-graph rank --task "doublet detection" --modality "scRNA-seq"
```

只接受执行验证或正式证据路径：

```bash
sckg-graph rank --task "doublet detection" --modality "scRNA-seq" --verified-only
```

生成交互式 HTML：

```bash
sckg-graph visualize --max-nodes 200
```

生成结果默认位于 `outputs/graph.html`，可直接用浏览器打开。界面是零前端依赖的单文件工作台，支持：

- 按名称、节点 ID 和属性搜索，并保留一跳邻居作为上下文；
- 按节点类型和治理层筛选；
- 缩放、平移、拖动节点和控制最大显示数量；
- 点击节点查看治理信息、属性、相邻关系并沿关系跳转；
- 使用 `--type` 预筛实体类型，使用 `--max-nodes` 控制大图导出规模。

例如只导出工具、任务和模态节点：

```bash
sckg-graph visualize --type Tool --type Task --type Modality --max-nodes 500
```

## 输入数据

默认数据目录为 `data/`。构建器会按存在情况读取：

```text
data/
├── catalog/scrna_tools_snapshot.json
├── scrna_tools.tsv
├── tool_publications.tsv
├── tool_benchmarks.tsv
├── evidence_candidates/
│   ├── formal_publication_audit.tsv
│   ├── formal_benchmark_audit.tsv
│   └── source_registry.tsv
└── indexes/
    ├── evidence_chunks.jsonl
    └── scrna_tools_catalog_chunks.jsonl
```

缺失的可选文件会被安全忽略。正式论文或基准要进入推荐级路径，还必须有审计表授权和已验证来源文本；仅出现在上游目录中的论文元数据仍然属于发现信息。

## 输出快照

`sckg-graph build` 默认写入 `data/knowledge_graph_v2/`：

- `nodes.jsonl`：经过 Pydantic 校验的节点记录；
- `edges.jsonl`：经过治理验证的关系记录；
- `quality_report.json`：悬空边、重复项、证据泄漏、连通性和覆盖率检查；
- `manifest.json`：快照版本、文件哈希、输入指纹及 Neo4j 导入状态。

该目录是生成物，默认不纳入 Git。需要发布固定数据版本时，可在 release 中附带压缩快照。

## Neo4j 导入

```bash
cp .env.example .env
export NEO4J_URI=neo4j://localhost:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD='your-password'
sckg-graph neo4j-import
```

导入器先将旧的 KG v2 快照标为非活动，再写入新快照；不会执行 `DETACH DELETE`，也不会改动已有的 `Tool`、`Task` 等旧命名空间。

## 测试

```bash
python -m unittest discover -s tests -v
python -m compileall -q src
```

## 仓库结构

```text
src/sckg_graph/
├── builder.py          # 多源数据装配、治理和质量检查
├── ontology.py         # 任务、模态、语言、硬件和算法本体归一化
├── models.py           # 图记录与治理约束模型
├── query.py            # 离线搜索、工具解释与保守排序
├── visualization.py    # 交互式 HTML 可视化
├── neo4j_importer.py   # 非破坏影子导入
├── neo4j_client.py     # 可选 Neo4j 驱动适配器
└── cli.py              # 命令行入口
```

详细治理说明见 [docs/evidence-governance.md](docs/evidence-governance.md)，节点和关系定义见 [docs/schema.md](docs/schema.md)。

## 数据与隐私

请勿提交患者数据、原始组学矩阵、数据库密码、内部服务器地址、私有证据全文或未获授权的第三方数据。仓库内置目录仅用于演示输入格式和确定性测试。

## License

当前仓库采用保留所有权利的占位许可，公开发布前应由权利人决定是否切换为 MIT、Apache-2.0 或其他许可证。
