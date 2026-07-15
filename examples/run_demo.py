"""Build the bundled graph and print one deterministic query result."""

from sckg_graph.builder import EvidenceGraphBuilder
from sckg_graph.paths import DEFAULT_DATA_DIR, DEFAULT_GRAPH_DIR, PROJECT_ROOT
from sckg_graph.query import EvidenceGraphQuery


def main() -> None:
    nodes, edges, report = EvidenceGraphBuilder(
        data_dir=DEFAULT_DATA_DIR,
        contract_root=PROJECT_ROOT / "contracts" / "tools",
        environment_root=PROJECT_ROOT / "environments",
        output_dir=DEFAULT_GRAPH_DIR,
    ).build(write=True)
    query = EvidenceGraphQuery(DEFAULT_GRAPH_DIR)
    matches = query.rank_tools(task="doublet detection", modality="scRNA-seq")
    print(f"Built {len(nodes)} nodes and {len(edges)} edges.")
    print(f"Integrity passed: {report.integrity_passed}")
    for match in matches:
        print(f"{match.tool_name}: {match.candidate_basis} ({match.graph_score:.2f})")


if __name__ == "__main__":
    main()
