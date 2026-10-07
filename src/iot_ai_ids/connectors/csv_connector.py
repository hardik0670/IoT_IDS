from __future__ import annotations

from pathlib import Path

import pandas as pd

from .base import BaseConnector, ConnectorHealth


class CsvConnector(BaseConnector):
    def __init__(
        self,
        path: str | Path,
        *,
        name: str = "csv-import",
        collection_mode: str = "dataset",
    ) -> None:
        self.path = Path(path)
        self.name = name
        self.collection_mode = collection_mode

    def test_connection(self) -> ConnectorHealth:
        if not self.path.exists():
            return ConnectorHealth(False, f"File not found: {self.path}")
        if self.path.suffix.lower() not in {".csv", ".tsv"}:
            return ConnectorHealth(False, "Only CSV and TSV files are supported by this connector")
        try:
            preview = pd.read_csv(
                self.path, nrows=5, sep="\t" if self.path.suffix == ".tsv" else ","
            )
        except (OSError, UnicodeError, ValueError, pd.errors.ParserError) as exc:
            return ConnectorHealth(False, f"Could not read file: {exc}")
        return ConnectorHealth(True, f"Readable dataset with {len(preview.columns)} columns")

    def collect_events(self, limit: int | None = None) -> pd.DataFrame:
        health = self.test_connection()
        if not health.healthy:
            raise ValueError(health.message)
        return pd.read_csv(
            self.path,
            nrows=limit,
            sep="\t" if self.path.suffix.lower() == ".tsv" else ",",
            low_memory=False,
        )
