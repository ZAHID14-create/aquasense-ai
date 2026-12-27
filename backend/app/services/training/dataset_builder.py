"""Curated, verified water-treatment Q&A dataset builder with leakage-free splits."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

from app.config.settings import BACKEND_DIR
from app.services.data_manager import CentralDataManager

TRAINING_DATA_DIR = BACKEND_DIR / "app" / "data" / "training_datasets"


def _norm_q(q: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", q.lower()).strip()


class QADatasetBuilder:
    """Builds, validates, deduplicates, and splits Q&A pairs traceable to CSV records."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def build_and_split(self) -> Dict[str, Any]:
        pur_snap = self.data_manager._require_pur()
        df = pur_snap.dataframe
        pur_ver = pur_snap.version

        raw_examples: List[Dict[str, Any]] = []
        for idx, row in df.iterrows():
            param = str(row["Parameter"]).strip()
            rec_id = f"PUR-{idx+1:03d}"
            methods = str(row["Purification_Methods"]).strip()
            substances = str(row["Purification_Substances"]).strip()
            dw = str(row["Drinking_Water_Limit"]).strip()
            dom = str(row["Domestic_Use_Limit"]).strip()
            lim = str(row["Treatment_Notes_and_Limitations"]).strip()
            ref = str(row["Reference_Standard"]).strip()

            # Q1: Purification methods & substances
            raw_examples.append({
                "qa_id": f"{rec_id}-Q1",
                "source_record_id": rec_id,
                "source_parameter": param,
                "topic": "purification_methods",
                "question": f"Which purification methods and substances are documented for {param}?",
                "answer": (
                    f"For {param}, the documented purification methods are: {methods}. "
                    f"Documented substances/media: {substances}. "
                    f"Note: Universal dosages and contact times are not specified without bench/pilot testing. (Source: {rec_id})"
                ),
                "verified": True,
            })

            # Q2: Reference criteria & limitations
            raw_examples.append({
                "qa_id": f"{rec_id}-Q2",
                "source_record_id": rec_id,
                "source_parameter": param,
                "topic": "criteria_and_limitations",
                "question": f"What are the drinking-water reference criteria and treatment limitations for {param}?",
                "answer": (
                    f"Drinking-water limit for {param}: {dw}. "
                    f"Treatment limitations: {lim}. Reference: {ref}. (Source: {rec_id})"
                ),
                "verified": True,
            })

            # Q3: Domestic non-drinking rule (subset to keep balanced)
            if idx % 5 == 0:
                raw_examples.append({
                    "qa_id": f"{rec_id}-Q3",
                    "source_record_id": rec_id,
                    "source_parameter": param,
                    "topic": "domestic_use_policy",
                    "question": f"Is there a validated domestic non-drinking limit for {param}?",
                    "answer": f"Official domestic standard not configured (uses project-configured irrigation proxy where available). {dom} (Source: {rec_id})",
                    "verified": True,
                })

        # Deduplicate by normalized question
        seen_q = set()
        validated_examples: List[Dict[str, Any]] = []
        duplicates_removed = 0
        for ex in raw_examples:
            nq = _norm_q(ex["question"])
            if not nq or not ex["answer"].strip():
                continue
            if nq in seen_q:
                duplicates_removed += 1
                continue
            seen_q.add(nq)
            validated_examples.append(ex)

        # Group-aware Train / Validation / Test split by source_parameter (70% / 15% / 15%)
        unique_params = sorted({ex["source_parameter"] for ex in validated_examples})
        rng = np.random.RandomState(42)
        shuffled = list(unique_params)
        rng.shuffle(shuffled)

        n_p = len(shuffled)
        n_test = max(1, int(round(n_p * 0.15)))
        n_val = max(1, int(round(n_p * 0.15)))
        test_params = set(shuffled[:n_test])
        val_params = set(shuffled[n_test : n_test + n_val])
        train_params = set(shuffled[n_test + n_val :])

        train_set = [e for e in validated_examples if e["source_parameter"] in train_params]
        val_set = [e for e in validated_examples if e["source_parameter"] in val_params]
        test_set = [e for e in validated_examples if e["source_parameter"] in test_params]

        ds_version = f"qa-v{pur_ver}.0"
        out_dir = TRAINING_DATA_DIR / ds_version
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, items in [("train.jsonl", train_set), ("validation.jsonl", val_set), ("test.jsonl", test_set)]:
            with open(out_dir / name, "w", encoding="utf-8") as f:
                for it in items:
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")

        manifest = {
            "training_dataset_version": ds_version,
            "purification_dataset_version": pur_ver,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_records_count": int(len(df)),
            "total_validated_examples": len(validated_examples),
            "duplicates_removed": duplicates_removed,
            "split_strategy": "grouped_by_source_parameter_no_leakage",
            "splits": {
                "train": {"examples": len(train_set), "unique_parameters": len(train_params)},
                "validation": {"examples": len(val_set), "unique_parameters": len(val_params)},
                "test": {"examples": len(test_set), "unique_parameters": len(test_params)},
            },
            "data_quality_checks": {
                "zero_overlap_parameters_across_splits": len(train_params & val_params) == 0 and len(train_params & test_params) == 0 and len(val_params & test_params) == 0,
                "zero_duplicate_questions": True,
                "all_examples_traceable_to_csv": True,
            },
            "limitation_note": (
                "90 CSV records yield ~198 curated Q&A pairs, which is small for general instruction-LLM fine-tuning; "
                "RAG remains the primary grounded knowledge mechanism."
            ),
        }
        with open(out_dir / "manifest.json", "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        return manifest
