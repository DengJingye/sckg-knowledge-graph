"""Command-line interface for building, querying, and exporting SCKG graphs."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from .builder import EvidenceGraphBuilder
from .neo4j_importer import Neo4jKGv2Importer
from .paths import (
    DEFAULT_CONTRACT_ROOT,
    DEFAULT_DATA_DIR,
    DEFAULT_ENVIRONMENT_ROOT,
    DEFAULT_GRAPH_DIR,
    PROJECT_ROOT,
)
from .query import EvidenceGraphQuery


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sckg-graph",
        description="Evidence-governed knowledge graph toolkit for single-cell omics.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Build a deterministic JSONL snapshot")
    build.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    build.add_argument("--contracts-dir", type=Path, default=DEFAULT_CONTRACT_ROOT)
    build.add_argument("--environments-dir", type=Path, default=DEFAULT_ENVIRONMENT_ROOT)
    build.add_argument("--packages-dir", type=Path, default=PROJECT_ROOT / "packages")
    build.add_argument("--output", type=Path, default=DEFAULT_GRAPH_DIR)

    search = sub.add_parser("search", help="Search nodes in a built snapshot")
    search.add_argument("query")
    search.add_argument("--graph-dir", type=Path, default=DEFAULT_GRAPH_DIR)
    search.add_argument("--type", action="append", dest="node_types")
    search.add_argument("--limit", type=int, default=20)

    explain = sub.add_parser("explain", help="Explain all governed paths for one tool")
    explain.add_argument("tool")
    explain.add_argument("--graph-dir", type=Path, default=DEFAULT_GRAPH_DIR)

    rank = sub.add_parser("rank", help="Rank graph matches for a task and modality")
    rank.add_argument("--task", required=True)
    rank.add_argument("--modality", required=True)
    rank.add_argument("--graph-dir", type=Path, default=DEFAULT_GRAPH_DIR)
    rank.add_argument("--limit", type=int, default=20)
    rank.add_argument("--verified-only", action="store_true")

    stats = sub.add_parser("stats", help="Print the snapshot quality report")
    stats.add_argument("--graph-dir", type=Path, default=DEFAULT_GRAPH_DIR)

    viz = sub.add_parser("visualize", help="Write an interactive standalone HTML graph")
    viz.add_argument("--graph-dir", type=Path, default=DEFAULT_GRAPH_DIR)
    viz.add_argument("--output", type=Path, default=PROJECT_ROOT / "outputs" / "graph.html")
    viz.add_argument("--type", action="append", dest="node_types")
    viz.add_argument("--max-nodes", type=int, default=300)

    neo = sub.add_parser("neo4j-import", help="Non-destructively import into a KGv2 namespace")
    neo.add_argument("--graph-dir", type=Path, default=DEFAULT_GRAPH_DIR)
    neo.add_argument("--uri", default=os.getenv("NEO4J_URI"))
    neo.add_argument("--user", default=os.getenv("NEO4J_USER"))
    neo.add_argument("--password", default=os.getenv("NEO4J_PASSWORD"))
    neo.add_argument("--batch-size", type=int, default=1000)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "build":
        nodes, edges, report = EvidenceGraphBuilder(
            data_dir=args.data_dir,
            contract_root=args.contracts_dir,
            environment_root=args.environments_dir,
            package_root=args.packages_dir,
            output_dir=args.output,
        ).build(write=True)
        _print({
            "status": "ok" if report.integrity_passed else "failed",
            "graph_dir": str(args.output.resolve()),
            "nodes": len(nodes),
            "edges": len(edges),
            "integrity_passed": report.integrity_passed,
            "warnings": report.warnings,
        })
        return 0 if report.integrity_passed else 2

    if args.command == "stats":
        path = args.graph_dir / "quality_report.json"
        if not path.is_file():
            raise SystemExit(f"Snapshot not found: {path}. Run 'sckg-graph build' first.")
        print(path.read_text(encoding="utf-8"))
        return 0

    if args.command == "visualize":
        from .visualization import render_snapshot_html

        output = render_snapshot_html(
            args.graph_dir,
            args.output,
            node_types=args.node_types,
            max_nodes=args.max_nodes,
        )
        _print({"status": "ok", "output": str(output.resolve())})
        return 0

    if args.command == "neo4j-import":
        missing = [name for name, value in (("--uri", args.uri), ("--user", args.user), ("--password", args.password)) if not value]
        if missing:
            raise SystemExit(f"Missing Neo4j connection values: {', '.join(missing)}")
        from .neo4j_client import Neo4jExecutor

        with Neo4jExecutor(args.uri, args.user, args.password) as client:
            result = Neo4jKGv2Importer(client.execute, batch_size=args.batch_size).import_snapshot(args.graph_dir)
        _print(result.__dict__ | {"passed": result.passed})
        return 0 if result.passed else 2

    query = EvidenceGraphQuery(args.graph_dir)
    if not query.available:
        raise SystemExit(f"Snapshot is empty or missing: {args.graph_dir}. Run 'sckg-graph build' first.")
    if args.command == "search":
        _print([
            node.model_dump(mode="json")
            for node in query.search(args.query, node_types=args.node_types, limit=args.limit)
        ])
    elif args.command == "explain":
        _print(query.explain_tool(args.tool).model_dump(mode="json"))
    elif args.command == "rank":
        _print([
            item.model_dump(mode="json")
            for item in query.rank_tools(
                task=args.task,
                modality=args.modality,
                limit=args.limit,
                include_hypotheses=not args.verified_only,
            )
        ])
    return 0


def _print(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, default=str))
