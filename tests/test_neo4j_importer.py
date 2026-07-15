import tempfile
import unittest
from pathlib import Path

from sckg_graph.builder import EvidenceGraphBuilder
from sckg_graph.neo4j_importer import Neo4jKGv2Importer


ROOT = Path(__file__).resolve().parents[1]


class FakeNeo4j:
    def __init__(self) -> None:
        self.calls = []
        self.node_count = 0
        self.edge_count = 0

    def execute(self, query, parameters):
        self.calls.append((query, parameters))
        if "MERGE (n:KGv2Node" in query:
            self.node_count += len(parameters["rows"])
        if "MERGE (source)-[r:KG_V2_REL" in query:
            self.edge_count += len(parameters["rows"])
        if "RETURN nodes, count(r) AS edges" in query:
            return [{"nodes": self.node_count, "edges": self.edge_count}]
        return []


class Neo4jImporterTests(unittest.TestCase):
    def test_shadow_import_is_non_destructive_and_count_checked(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            tmp_path = Path(folder)
            graph_dir = tmp_path / "graph"
            nodes, edges, _ = EvidenceGraphBuilder(
                data_dir=ROOT / "data",
                contract_root=ROOT / "contracts" / "tools",
                environment_root=ROOT / "environments",
                package_root=tmp_path / "packages",
                output_dir=graph_dir,
            ).build(write=True)
            fake = FakeNeo4j()

            result = Neo4jKGv2Importer(fake.execute, batch_size=2).import_snapshot(graph_dir)
            queries = "\n".join(query for query, _ in fake.calls)

            self.assertTrue(result.passed)
            self.assertEqual(result.imported_nodes, len(nodes))
            self.assertEqual(result.imported_edges, len(edges))
            self.assertIn("KGv2Node", queries)
            self.assertIn("KG_V2_REL", queries)
            self.assertNotIn("DETACH DELETE", queries)


if __name__ == "__main__":
    unittest.main()
