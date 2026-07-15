"""Small Neo4j adapter used by the optional import command."""

from __future__ import annotations

from typing import Any


class Neo4jExecutor:
    def __init__(self, uri: str, user: str, password: str) -> None:
        try:
            from neo4j import GraphDatabase
        except ImportError as exc:  # pragma: no cover - optional dependency guard
            raise RuntimeError("Neo4j import requires: pip install 'sckg-graph[neo4j]'") from exc
        self._driver = GraphDatabase.driver(uri, auth=(user, password))

    def execute(self, query: str, parameters: dict[str, Any]) -> list[dict[str, Any]]:
        records, _, _ = self._driver.execute_query(query, parameters_=parameters)
        return [record.data() for record in records]

    def close(self) -> None:
        self._driver.close()

    def __enter__(self) -> "Neo4jExecutor":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
