from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class ConnectorHealth:
    healthy: bool
    message: str
    records_available: int | None = None


class BaseConnector(ABC):
    """Contract shared by dataset, replay, sensor, and device connectors."""

    name: str
    collection_mode: str

    @abstractmethod
    def test_connection(self) -> ConnectorHealth:
        raise NotImplementedError

    @abstractmethod
    def collect_events(self, limit: int | None = None) -> pd.DataFrame:
        raise NotImplementedError
