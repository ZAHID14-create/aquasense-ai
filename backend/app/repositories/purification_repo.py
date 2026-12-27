"""Repository for loading the AquaSense AI Master Purification Knowledge CSV dataset."""

from pathlib import Path
from typing import Tuple

import pandas as pd

from app.repositories.water_quality_repo import compute_file_sha256


class PurificationRepository:
    """Reads the master purification knowledge CSV safely without altering columns or thresholds."""

    def load_purification_dataset(self, csv_path: Path) -> Tuple[pd.DataFrame, str]:
        if not csv_path.exists():
            raise FileNotFoundError(f"Master purification dataset not found: {csv_path}")

        checksum = compute_file_sha256(csv_path)
        last_exc: Exception | None = None
        df: pd.DataFrame | None = None
        for enc in ("utf-8-sig", "utf-8", "cp1252"):
            try:
                df = pd.read_csv(csv_path, encoding=enc, keep_default_na=True)
                break
            except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
                last_exc = exc
        if df is None:
            raise ValueError(f"Unable to parse purification CSV '{csv_path.name}': {last_exc}")

        if df.empty or len(df.columns) == 0:
            raise ValueError(f"Master purification CSV '{csv_path.name}' contains no records or columns.")

        df.columns = [str(c).strip() for c in df.columns]
        return df, checksum
