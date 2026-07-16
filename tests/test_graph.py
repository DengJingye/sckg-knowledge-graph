from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from sckg_graph.builder import EvidenceGraphBuilder
from sckg_graph.models import KGGovernance
from sckg_graph.query import EvidenceGraphQuery
from sckg_graph.visualization import render_snapshot_html


ROOT = Path(__file__).resolve().parents[1]


def _build(tmp_path: Path):
    output = tmp_path / "graph"
    result = EvidenceGraphBuilder(
        data_dir=ROOT / "data",
        contract_root=ROOT / "contracts" / "tools",
        environment_root=ROOT / "environments",
        package_root=tmp_path / "packages",
        output_dir=output,
    ).build(write=True)
    return output, result


class GraphTests(unittest.TestCase):
    def test_governance_blocks_non_trusted_recommendation(self) -> None:
        with self.assertRaises(ValidationError):
            KGGovernance(layer="frozen", recommendation_eligible=True, source_bound=True)

    def test_demo_snapshot_is_deterministic_and_integrity_checked(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            tmp_path = Path(folder)
            output, (nodes, edges, quality) = _build(tmp_path)
            first_manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            EvidenceGraphBuilder(
                data_dir=ROOT / "data",
                contract_root=ROOT / "contracts" / "tools",
                environment_root=ROOT / "environments",
                package_root=tmp_path / "packages",
                output_dir=output,
            ).build(write=True)
            second_manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))

            self.assertGreater(len(nodes), 20)
            self.assertGreater(len(edges), 20)
            self.assertTrue(quality.integrity_passed)
            self.assertEqual(quality.dangling_edge_count, 0)
            self.assertEqual(first_manifest["nodes_sha256"], second_manifest["nodes_sha256"])
            self.assertEqual(first_manifest["edges_sha256"], second_manifest["edges_sha256"])

    def test_query_explains_verified_contract(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output, _ = _build(Path(folder))
            explanation = EvidenceGraphQuery(output).explain_tool("Scrublet")

            self.assertEqual(explanation.trusted_tasks, ["doublet detection"])
            self.assertEqual(len(explanation.contracts), 1)
            self.assertEqual(len(explanation.environments), 1)
            self.assertTrue(any("conditional" in item.casefold() for item in explanation.warnings))

    def test_rank_separates_verified_from_catalog_recall(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output, _ = _build(Path(folder))
            query = EvidenceGraphQuery(output)
            verified = query.rank_tools(task="doublet detection", modality="single-cell RNA-seq")
            catalog = query.rank_tools(task="data integration", modality="scRNA-seq")

            self.assertEqual(verified[0].tool_name, "Scrublet")
            self.assertEqual(verified[0].candidate_basis, "execution_verified")
            self.assertEqual({item.candidate_basis for item in catalog}, {"catalog_metadata"})

    def test_search_filters_node_types(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output, _ = _build(Path(folder))
            results = EvidenceGraphQuery(output).search("Python", node_types=["Language"])
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].label, "Python")

    def test_visualization_is_self_contained(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            tmp_path = Path(folder)
            output, _ = _build(tmp_path)
            html_path = render_snapshot_html(output, tmp_path / "graph.html")
            document = html_path.read_text(encoding="utf-8")
            self.assertIn("<svg", document)
            self.assertIn('id="searchInput"', document)
            self.assertIn('id="nodeLimit"', document)
            self.assertIn('id="inspectorContent"', document)
            self.assertIn("addEventListener('wheel'", document)
            self.assertIn("data-filter-kind=\"type\"", document)
            self.assertNotIn("https://cdn", document)
            payload_match = re.search(
                r'<script id="graphData" type="application/json">(.*?)</script>',
                document,
                re.DOTALL,
            )
            self.assertIsNotNone(payload_match)
            payload = json.loads(payload_match.group(1))
            self.assertEqual(payload["summary"]["renderedNodes"], len(payload["nodes"]))
            self.assertEqual(payload["summary"]["renderedEdges"], len(payload["edges"]))


if __name__ == "__main__":
    unittest.main()
