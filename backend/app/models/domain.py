"""Internal domain models for AquaSense AI centralized data management."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd


@dataclass
class DatasetVersionRecord:
    """Tracks a validated dataset version snapshot."""

    dataset_key: str
    version: int
    checksum_sha256: str
    row_count: int
    column_count: int
    loaded_at: datetime
    status: str  # "active" | "superseded" | "validation_failed"
    notes: str = ""


@dataclass
class WaterQualitySnapshot:
    """In-memory validated snapshot of the primary water-quality dataset."""

    dataframe: pd.DataFrame
    available_sheets: List[str]
    selected_sheet: str
    checksum_sha256: str
    version: int
    loaded_at: datetime
    parameter_columns: List[str]
    metadata_columns: List[str]
    validation_report: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PurificationSnapshot:
    """In-memory validated snapshot of the purification reference standards dataset."""

    dataframe: pd.DataFrame
    checksum_sha256: str
    version: int
    loaded_at: datetime
    validation_report: Dict[str, Any] = field(default_factory=dict)
