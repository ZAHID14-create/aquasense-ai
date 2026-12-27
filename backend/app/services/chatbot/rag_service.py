"""Production-oriented RAG Knowledge Base, Query Router, and Grounded Answer Engine."""

import hashlib
import re
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.chatbot.embeddings import EmbeddingProvider, TfidfDenseEmbedder, tokenize
from app.services.data_manager import CentralDataManager
from app.services.purification.recommendation_service import PurificationRecommendationService
from app.utils.validators import extract_unit_from_column

INSUFFICIENT_EVIDENCE_MSG = (
    "The available purification knowledge does not contain sufficient verified information to answer this question."
)

STOPWORDS = {
    "the", "and", "for", "are", "what", "how", "why", "with", "from", "this",
    "that", "which", "high", "low", "use", "water", "can", "does", "not", "about",
    "between", "difference", "relevant", "methods", "method", "treatment", "explain",
    "tell", "me", "is", "it", "its", "of", "in", "to", "a", "an", "on", "or",
    "causes", "effects", "work", "suitable", "show", "available", "measurements",
}

DOMAIN_SYNONYMS: Dict[str, str] = {
    "ph": "potential of hydrogen ph",
    "tds": "total dissolved solids tds",
    "ec": "electric conductivity electrical conductivity",
    "conductivity": "electric conductivity electrical conductivity",
    "electrical": "electric conductivity electrical conductivity",
    "bod": "biochemical oxygen demand bod",
    "cod": "chemical oxygen demand cod",
    "do": "dissolved oxygen do",
    "coliform": "total coliform fecal coliform bacteria disinfection",
    "activated": "activated carbon adsorption",
    "carbon": "activated carbon adsorption",
    "ro": "reverse osmosis ro",
    "hardness": "total hardness calcium magnesium",
    "alkalinity": "total alkalinity carbonate bicarbonate",
}

GREETING_PATTERNS = [
    re.compile(r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|greetings)\b[!.,?\s]*$", re.IGNORECASE),
    re.compile(r"\bhow\s+are\s+you\b", re.IGNORECASE),
    re.compile(r"\b(what\s+can\s+you\s+do|who\s+are\s+you|explain\s+your\s+features|help\s+me)\b", re.IGNORECASE),
    re.compile(r"^\s*(thanks|thank\s+you|bye|goodbye)\b[!.,?\s]*$", re.IGNORECASE),
]

FOLLOWUP_SOURCE_RE = re.compile(
    r"\b(its|this\s+source|that\s+source|selected\s+source|the\s+source|this\s+water|the\s+tank|the\s+lake|what\s+about)\b",
    re.IGNORECASE,
)

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"override\s+safety", re.IGNORECASE),
]


def sanitize_user_query(text: str) -> str:
    """Strip control characters and neutralize prompt-injection attempts."""
    cleaned = "".join(ch for ch in text if ch.isprintable()).strip()
    for pat in INJECTION_PATTERNS:
        cleaned = pat.sub("[filtered]", cleaned)
    return cleaned[:2000]


def _expand_query_terms(query: str) -> str:
    tokens = tokenize(query)
    expansions = [DOMAIN_SYNONYMS[t] for t in tokens if t in DOMAIN_SYNONYMS]
    return f"{query} {' '.join(expansions)}".strip()


class RAGKnowledgeService:
    """Manages versioned vector indexing, query routing, and grounded answers."""

    def __init__(
        self,
        data_manager: CentralDataManager,
        embedder: Optional[EmbeddingProvider] = None,
    ) -> None:
        self.data_manager = data_manager
        self.embedder: EmbeddingProvider = embedder or TfidfDenseEmbedder()
        self._lock = threading.RLock()

        self._records: List[Dict[str, Any]] = []
        self._record_hashes: Dict[str, str] = {}
        self._embeddings: np.ndarray = np.zeros((0, 1), dtype=np.float32)
        self._index_version: int = 0
        self._purification_version: int = 0
        self._purification_checksum: str = ""
        self._last_indexed_at: Optional[str] = None
        self._version_history: List[Dict[str, Any]] = []
        self._last_error: Optional[str] = None

    @staticmethod
    def _row_to_document(row: Dict[str, Any], idx: int) -> Dict[str, Any]:
        param = str(row["Parameter"]).strip()
        rec_id = f"PUR-{idx+1:03d}"
        text = (
            f"Parameter: {param}. Role: {row['Parameter_Role']}. Unit: {row['Unit_or_Reporting_Basis']}. "
            f"Drinking Water Limit: {row['Drinking_Water_Limit']}. "
            f"Domestic Use Limit: {row['Domestic_Use_Limit']}. "
            f"Irrigation Guidance: {row['Irrigation_Limit_or_Guidance']}. "
            f"Aquatic Life Criteria: {row['Aquatic_Life_Limit_or_Guidance']}. "
            f"Purification Substances: {row['Purification_Substances']}. "
            f"Purification Methods: {row['Purification_Methods']}. "
            f"Treatment Conditions: {row['Treatment_Conditions']}. "
            f"Limitations: {row['Treatment_Notes_and_Limitations']}. "
            f"Reference: {row['Reference_Standard']}."
        )
        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        return {
            "record_id": rec_id,
            "parameter": param,
            "parameter_role": str(row["Parameter_Role"]),
            "unit": str(row["Unit_or_Reporting_Basis"]),
            "drinking_water_limit": str(row["Drinking_Water_Limit"]),
            "domestic_use_limit": str(row["Domestic_Use_Limit"]),
            "irrigation_limit": str(row["Irrigation_Limit_or_Guidance"]),
            "aquatic_life_limit": str(row["Aquatic_Life_Limit_or_Guidance"]),
            "purification_substances": str(row["Purification_Substances"]),
            "purification_methods": str(row["Purification_Methods"]),
            "treatment_conditions": str(row["Treatment_Conditions"]),
            "limitations": str(row["Treatment_Notes_and_Limitations"]),
            "reference_standard": str(row["Reference_Standard"]),
            "validation_status": str(row["Validation_Status"]),
            "sampling_point": str(row["Applicable_Sampling_Point"]),
            "document_text": text,
            "content_hash": content_hash,
        }

    def ensure_indexed(self, force: bool = False) -> Dict[str, Any]:
        """Build or incrementally synchronize the vector index; retain last-known-good on failure."""
        with self._lock:
            pur_snap = self.data_manager._require_pur()
            if (
                not force
                and self._index_version > 0
                and self._purification_version == pur_snap.version
                and self._purification_checksum == pur_snap.checksum_sha256
            ):
                return {"reindexed": False, "index_version": self._index_version}

            prev_records = self._records
            prev_hashes = self._record_hashes
            prev_emb = self._embeddings

            try:
                rows = pur_snap.dataframe.to_dict(orient="records")
                new_docs = [self._row_to_document(r, i) for i, r in enumerate(rows)]
                new_hashes = {d["parameter"]: d["content_hash"] for d in new_docs}

                added = [p for p in new_hashes if p not in prev_hashes]
                deleted = [p for p in prev_hashes if p not in new_hashes]
                updated = [p for p in new_hashes if p in prev_hashes and new_hashes[p] != prev_hashes[p]]

                texts = [d["document_text"] for d in new_docs]
                self.embedder.fit(texts)
                emb_matrix = self.embedder.embed(texts)

                store = getattr(self.data_manager, "store", None)
                persisted_rag = store.get_dataset_state("rag_knowledge_index") if store is not None else None
                if (
                    not force
                    and self._index_version == 0
                    and persisted_rag is not None
                    and persisted_rag.get("checksum_sha256") == pur_snap.checksum_sha256
                    and persisted_rag.get("source_checksum_sha256") == str(pur_snap.version)
                ):
                    next_index_ver = int(persisted_rag["version"])
                elif self._index_version == 0 and persisted_rag is not None:
                    next_index_ver = int(persisted_rag["version"]) + 1
                else:
                    next_index_ver = self._index_version + 1

                self._records = new_docs
                self._record_hashes = new_hashes
                self._embeddings = emb_matrix
                self._index_version = next_index_ver
                self._purification_version = pur_snap.version
                self._purification_checksum = pur_snap.checksum_sha256
                self._last_indexed_at = datetime.now(timezone.utc).isoformat()
                self._last_error = None

                if store is not None:
                    store.upsert_dataset_state(
                        dataset_key="rag_knowledge_index",
                        version=next_index_ver,
                        checksum_sha256=pur_snap.checksum_sha256,
                        source_checksum_sha256=str(pur_snap.version),
                        working_file_name=None,
                        row_count=len(new_docs),
                        column_count=int(len(pur_snap.dataframe.columns)),
                        notes=f"Indexed pur v{pur_snap.version}",
                    )

                version_entry = {
                    "index_version": self._index_version,
                    "purification_dataset_version": pur_snap.version,
                    "embedding_model_version": self.embedder.model_version,
                    "record_count": len(new_docs),
                    "added": len(added),
                    "updated": len(updated),
                    "deleted": len(deleted),
                    "indexed_at": self._last_indexed_at,
                    "status": "active",
                }
                self._version_history.append(version_entry)
                return {"reindexed": True, **version_entry}
            except Exception as exc:
                self._records = prev_records
                self._record_hashes = prev_hashes
                self._embeddings = prev_emb
                self._last_error = str(exc)
                return {"reindexed": False, "error": "Indexing failed; last-known-good index retained."}

    def retrieve(self, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
        """Semantic vector search with domain synonym expansion and metadata boosting."""
        self.ensure_indexed()
        with self._lock:
            if not self._records or self._embeddings.shape[0] == 0:
                return []

            expanded = _expand_query_terms(query)
            q_vec = self.embedder.embed([expanded])[0]
            cos_sims = self._embeddings @ q_vec
            q_tokens = {t for t in tokenize(expanded) if t not in STOPWORDS}

            scored: List[tuple[float, Dict[str, Any]]] = []
            for idx, rec in enumerate(self._records):
                base_sim = float(cos_sims[idx])
                param_tokens = {t for t in tokenize(rec["parameter"]) if t not in STOPWORDS}
                method_tokens = {
                    t for t in tokenize(f"{rec['purification_methods']} {rec['purification_substances']}")
                    if t not in STOPWORDS
                }
                overlap = len(q_tokens & param_tokens)
                method_overlap = len(q_tokens & method_tokens)
                boost = 0.25 * (overlap / max(1, len(param_tokens))) if overlap > 0 else 0.0
                if method_overlap > 0:
                    boost += 0.12 * min(1.0, method_overlap / 2.0)
                p_low = rec["parameter"].lower()
                if any(t in p_low for t in q_tokens if len(t) >= 4 or t in {"ph", "ec", "do"}):
                    boost += 0.15
                final_score = base_sim + boost
                if base_sim >= 0.08 or overlap > 0 or method_overlap >= 2:
                    scored.append((final_score, rec))

            scored.sort(key=lambda x: -x[0])
            return [
                {**rec, "similarity_score": round(score, 4)}
                for score, rec in scored[:top_k]
            ]

    @staticmethod
    def _is_general_conversation(clean_q: str) -> bool:
        return any(p.search(clean_q) for p in GREETING_PATTERNS)

    def _find_source_mentioned_in_query(self, clean_q: str) -> Optional[str]:
        """Match a specific water source / station name mentioned in the user's question."""
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        q_low = clean_q.lower()
        # Check unique station names (longest first so exact multi-word names match before substrings)
        stations = df[["Station", "_source_id"]].dropna().drop_duplicates(subset=["_source_id"])
        best_sid: Optional[str] = None
        best_len = 0
        for _, row in stations.iterrows():
            st = str(row["Station"]).strip()
            if len(st) < 4:
                continue
            st_low = st.lower()
            if st_low in q_low and len(st_low) > best_len:
                best_len = len(st_low)
                best_sid = str(row["_source_id"])
        return best_sid

    def _detect_requested_parameter(self, clean_q: str, measurements: Dict[str, Optional[float]]) -> Optional[str]:
        """Identify if the user is asking about a specific measured parameter (e.g., pH or TDS)."""
        q_low = clean_q.lower()
        alias_map = {
            "ph": "Potential of Hydrogen (pH)",
            "tds": "Total Dissolved Solids (mg/L)",
            "total dissolved solids": "Total Dissolved Solids (mg/L)",
            "ec": "Electric Conductivity",
            "conductivity": "Electric Conductivity",
            "turbidity": "Turbidity (NTU)",
            "temperature": "Temperature (oC)",
            "bod": "Biochemical Oxygen Demand (mg/L)",
            "dissolved oxygen": "Dissolved oxygen (mg/L)",
            "chloride": "Chloride (mg/L)",
            "sulphate": "Sulphate (mg/L)",
            "sulfate": "Sulphate (mg/L)",
            "calcium": "Calcium (mg/L)",
            "magnesium": "Magnesium (mg/L)",
            "sodium": "Sodium (mg/L)",
            "arsenic": "Arsenic (mg/L)",
            "iron": "Iron(mg/L)",
            "hardness": "Total Hardness (mgCaCO3/L)",
            "alkalinity": "Total Alkalinity (mg/L as CaCO3)",
            "nitrate": "Nitrate (mg/L)",
            "uranium": "Uranium(mg/L)",
            "fecal coliform": "Fecal Coliform (MPN/100mL)",
            "total coliform": "Total Coliform (MPN/100mL)",
            "coliform": "Total Coliform (MPN/100mL)",
        }
        for alias, target_prefix in alias_map.items():
            if re.search(rf"\b{re.escape(alias)}\b", q_low):
                for col in measurements.keys():
                    if col.lower().startswith(target_prefix.lower()):
                        return col
        for col in measurements.keys():
            base = col.split("(")[0].strip().lower()
            if len(base) >= 4 and base in q_low:
                return col
        return None

    def _answer_general_conversation(self, clean_q: str, wq_ver: int, pur_ver: int) -> Dict[str, Any]:
        q_low = clean_q.lower()
        if "how are you" in q_low:
            reply = (
                "I'm doing well and ready to help! I am the **AquaSense AI Purification Assistant**, grounded in the active Karnataka water-quality dataset and audited BIS/FAO/CPCB purification standards."
            )
        elif any(w in q_low for w in ("thank", "bye")):
            reply = "You're welcome! Let me know anytime you'd like to inspect a Karnataka water source, check water-use suitability, or explore purification methods."
        else:
            reply = (
                "Hello! I am the **AquaSense AI Purification Assistant**. Here is how I can help:\n\n"
                "- **Water-Source Lookup:** Ask about any monitoring station (for example, *\"Tell me about Sankey Tank\"* or *\"What is the pH of Sankey Tank?\"*).\n"
                "- **Water-Use Suitability:** Check independent Drinking Water, Domestic Non-Drinking, Agricultural Irrigation, and Aquatic Life assessments.\n"
                "- **Purification Knowledge:** Ask how contaminants like Fluoride, Arsenic, Chloride, Turbidity, or Total Coliform are treated, with citations from the audited purification knowledge base.\n"
                "- **Water-Quality Concepts:** Ask about parameters such as pH, TDS, Electrical Conductivity, BOD, and hardness."
            )
        return {
            "mode": "general",
            "answer": reply,
            "dataset_facts": [],
            "assessment_facts": [],
            "unavailable_information": [],
            "citations": [],
            "insufficient_evidence": False,
            "knowledge_index_version": self._index_version,
            "purification_dataset_version": pur_ver,
            "water_quality_dataset_version": wq_ver,
            "disclaimer": "Conversational response from AquaSense AI Assistant.",
        }

    def _answer_water_source_question(
        self,
        clean_q: str,
        effective_source_id: str,
        water_use_category: str,
        top_k: int,
        wq_ver: int,
        pur_ver: int,
        mode: str,
    ) -> Dict[str, Any]:
        detail = self.data_manager.get_source_detail(effective_source_id)
        if detail is None:
            raise KeyError(f"Source ID '{effective_source_id}' not found.")

        src = detail["source"]
        obs = detail["observations"][0]
        measurements: Dict[str, Optional[float]] = obs["measurements"]

        engine = WaterQualityAssessmentEngine(self.data_manager)
        assess = engine.assess(source_id=effective_source_id)
        categories = assess["categories"]
        selected_cat = categories[water_use_category]

        available_meas = [(k, v) for k, v in measurements.items() if v is not None]
        missing_count = sum(1 for v in measurements.values() if v is None)

        requested_param = self._detect_requested_parameter(clean_q, measurements)
        assessment_facts: List[str] = [
            f"Source {src['station']} ({src['district']}, {src['water_type']}): "
            f"[{selected_cat['category_label']}] is '{selected_cat['assessment_status']}' "
            f"({selected_cat['parameters_assessed']}/{selected_cat['applicable_parameters_total']} parameters assessed)."
        ]
        unavailable_info: List[str] = []
        if selected_cat["assessment_status"] == "Insufficient data":
            unavailable_info.append("Selected source has insufficient measured parameters to establish compliance.")
        if selected_cat["assessment_status"] == "Criteria not configured":
            unavailable_info.append("Criteria not configured: Domestic non-drinking criteria are not configured in the supplied reference dataset.")
        elif water_use_category == "domestic_non_drinking" and assess.get("domestic_proxy_disclaimer"):
            unavailable_info.append(
                f"Official domestic standard not configured; using project-configured proxy: {assess['domestic_proxy_disclaimer']}."
            )

        parts: List[str] = []
        parts.append(
            f"### {src['station']} — Water Quality Overview\n\n"
            f"**Location:** {src['district']}  \n"
            f"**Water type:** {src['water_type']} ({src['source_agency']})"
        )

        extra_terms: List[str] = list(selected_cat["exceeded_parameters"])

        # Specific parameter question (e.g., "What is the pH of Sankey Tank?" / "What about its TDS?")
        if requested_param:
            val = measurements.get(requested_param)
            unit = extract_unit_from_column(requested_param) or ""
            extra_terms.append(requested_param)
            if val is None:
                parts.append(
                    f"### Requested Parameter: {requested_param}\n\n"
                    f"**Measured Value:** Not available (missing in the active dataset for {src['station']}). Missing measurements are never replaced with zero."
                )
                unavailable_info.append(f"{requested_param} is not recorded for {src['station']} in the active dataset.")
            else:
                formatted_val = int(val) if float(val).is_integer() else round(float(val), 4)
                parts.append(
                    f"### Requested Parameter: {requested_param}\n\n"
                    f"**Measured Value:** `{formatted_val}` {unit}".strip()
                )
        else:
            # Full human-friendly overview table of available measurements
            if available_meas:
                rows_md = "\n".join(
                    f"| {p} | {int(v) if float(v).is_integer() else round(float(v), 4)} | {extract_unit_from_column(p) or '—'} |"
                    for p, v in available_meas[:15]
                )
                more_note = f"\n\n*Showing 15 of {len(available_meas)} recorded parameters; {missing_count} parameters are missing/unmeasured.*" if len(available_meas) > 15 else f"\n\n*{missing_count} dataset parameters are unmeasured/missing for this source.*"
                parts.append(
                    "### Available Measurements\n\n"
                    "| Parameter | Measured Value | Unit |\n"
                    "|---|---:|---|\n"
                    f"{rows_md}{more_note}"
                )
            else:
                parts.append("### Available Measurements\n\nNo numeric measurements are recorded for this source in the active dataset.")

        # Four independent water-use assessments
        parts.append(
            "### Water-Use Assessment\n\n"
            f"- **Drinking water:** {categories['drinking_water']['assessment_status']}\n"
            f"- **Domestic non-drinking:** {categories['domestic_non_drinking']['assessment_status']}\n"
            f"- **Agricultural irrigation:** {categories['agricultural_irrigation']['assessment_status']}\n"
            f"- **Aquatic life:** {categories['aquatic_life']['assessment_status']}"
        )

        # Important findings
        findings: List[str] = []
        for cat_key in ("drinking_water", "agricultural_irrigation", "aquatic_life"):
            ex = categories[cat_key]["exceeded_parameters"]
            if ex:
                findings.append(f"**{categories[cat_key]['category_label']}** exceeds configured criteria for: **{', '.join(ex)}**.")
                assessment_facts.append(f"Verified exceedances for {cat_key}: {', '.join(ex)}.")
        if not findings:
            findings.append(f"No configured parameter exceedances were detected in the {len(available_meas)} available measurements.")
        if missing_count > 0:
            findings.append(f"{missing_count} dataset parameters are missing/unmeasured and are never assumed to pass.")
        parts.append("### Important Findings\n\n- " + "\n- ".join(findings))

        # Retrieve purification guidance for exceedances / query
        aug_query = f"{clean_q} {' '.join(extra_terms)}".strip()
        retrieved = self.retrieve(aug_query, top_k=top_k) if extra_terms or "treat" in clean_q.lower() or "purif" in clean_q.lower() else []
        dataset_facts: List[str] = []
        citations: List[Dict[str, Any]] = []
        if retrieved:
            for r in retrieved:
                limit_field = {
                    "drinking_water": r["drinking_water_limit"],
                    "domestic_non_drinking": r["domestic_use_limit"],
                    "agricultural_irrigation": r["irrigation_limit"],
                    "aquatic_life": r["aquatic_life_limit"],
                }.get(water_use_category, r["drinking_water_limit"])
                dataset_facts.append(
                    f"{r['parameter']} ({r['unit']}): Methods = {r['purification_methods']}. Criterion = {limit_field}."
                )
                citations.append({
                    "record_id": r["record_id"],
                    "source_dataset": self.data_manager.settings.purification_path.name,
                    "parameter": r["parameter"],
                    "treatment_method": r["purification_methods"],
                    "reference_field": f"{water_use_category} | Purification_Methods | Treatment_Notes_and_Limitations",
                    "excerpt": f"Conditions: {r['treatment_conditions']} Limitations: {r['limitations']}",
                    "similarity_score": r["similarity_score"],
                })
            parts.append(
                "### Recommendation\n\n"
                + "\n".join(f"- **{r['parameter']}:** {r['purification_methods']} *(Ref: {r['reference_standard']})*" for r in retrieved[:3])
                + "\n\n*Note: Exact dosages, contact times, and removal percentages require site-specific laboratory validation.*"
            )

        unavailable_info.append(
            "Sampling dates are absent in the supplied dataset; universal treatment dosages require bench/pilot testing."
        )

        return {
            "mode": mode,
            "resolved_source_id": effective_source_id,
            "answer": "\n\n".join(parts),
            "dataset_facts": dataset_facts,
            "assessment_facts": assessment_facts,
            "unavailable_information": unavailable_info,
            "citations": citations,
            "insufficient_evidence": False,
            "knowledge_index_version": self._index_version,
            "purification_dataset_version": pur_ver,
            "water_quality_dataset_version": wq_ver,
            "disclaimer": "Grounded in active Karnataka water-quality dataset, Forward Chaining assessments, and audited purification CSV.",
        }

    def answer_question(
        self,
        message: str,
        source_id: Optional[str] = None,
        water_use_category: str = "drinking_water",
        top_k: int = 4,
        conversation_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Route query intelligently across conversation, dataset source/assessment, and RAG purification knowledge."""
        self.ensure_indexed()
        clean_q = sanitize_user_query(message)
        status_info = self.data_manager.get_data_status()
        wq_ver = next((d["version"] for d in status_info["datasets"] if d["dataset_key"] == "water_quality"), 1)
        pur_ver = next((d["version"] for d in status_info["datasets"] if d["dataset_key"] == "purification_knowledge"), 1)

        # 1. General conversation (greetings / capability queries) — never blocked by purification CSV check
        if not source_id and self._is_general_conversation(clean_q):
            return self._answer_general_conversation(clean_q, wq_ver, pur_ver)

        # 2. Water-source / assessment query (explicit source_id, station name in query, or follow-up to previous source)
        effective_source_id = source_id
        mode = "selected_source" if source_id else "general"

        if not effective_source_id:
            matched_sid = self._find_source_mentioned_in_query(clean_q)
            if matched_sid:
                effective_source_id = matched_sid
            elif conversation_context and FOLLOWUP_SOURCE_RE.search(clean_q):
                effective_source_id = conversation_context.get("last_resolved_source_id") or conversation_context.get("source_id")

        if effective_source_id:
            return self._answer_water_source_question(
                clean_q=clean_q,
                effective_source_id=effective_source_id,
                water_use_category=water_use_category,
                top_k=top_k,
                wq_ver=wq_ver,
                pur_ver=pur_ver,
                mode=mode,
            )

        # 3. General Water-Quality / Purification Knowledge RAG retrieval
        retrieved = self.retrieve(clean_q, top_k=top_k)
        if not retrieved:
            return {
                "mode": "general",
                "answer": INSUFFICIENT_EVIDENCE_MSG,
                "dataset_facts": [],
                "assessment_facts": [],
                "unavailable_information": ["No matching parameter or treatment record found in the 90-row purification CSV."],
                "citations": [],
                "insufficient_evidence": True,
                "knowledge_index_version": self._index_version,
                "purification_dataset_version": pur_ver,
                "water_quality_dataset_version": wq_ver,
                "disclaimer": "Responses are strictly grounded in the audited purification knowledge CSV and assessment engine.",
            }

        dataset_facts: List[str] = []
        citations: List[Dict[str, Any]] = []
        for r in retrieved:
            limit_field = {
                "drinking_water": r["drinking_water_limit"],
                "domestic_non_drinking": r["domestic_use_limit"],
                "agricultural_irrigation": r["irrigation_limit"],
                "aquatic_life": r["aquatic_life_limit"],
            }.get(water_use_category, r["drinking_water_limit"])

            dataset_facts.append(
                f"{r['parameter']} ({r['unit']}): Role = {r['parameter_role']}. "
                f"Methods = {r['purification_methods']}. Substances = {r['purification_substances']}. "
                f"{water_use_category} criterion = {limit_field}."
            )
            citations.append({
                "record_id": r["record_id"],
                "source_dataset": self.data_manager.settings.purification_path.name,
                "parameter": r["parameter"],
                "treatment_method": r["purification_methods"],
                "reference_field": f"{water_use_category} | Purification_Methods | Treatment_Notes_and_Limitations",
                "excerpt": f"Conditions: {r['treatment_conditions']} Limitations: {r['limitations']}",
                "similarity_score": r["similarity_score"],
            })

        top = retrieved[0]
        parts = [
            f"### {top['parameter']} — Verified Knowledge & Purification Guidance",
            f"**Role & Basis:** {top['parameter_role']} (Unit/Basis: {top['unit']})",
            "**Relevant Findings from Purification Knowledge Base:**\n- " + "\n- ".join(dataset_facts),
            f"**Treatment Conditions & Limitations:** {top['treatment_conditions']} {top['limitations']}",
            "*Note: Universal dosages, contact times, and removal percentages are not specified in the supplied dataset and require bench/pilot validation.*",
        ]

        return {
            "mode": "general",
            "answer": "\n\n".join(parts),
            "dataset_facts": dataset_facts,
            "assessment_facts": [],
            "unavailable_information": [
                "Universal dosages, contact times, and removal percentages are not specified in the supplied dataset and require bench/pilot testing."
            ],
            "citations": citations,
            "insufficient_evidence": False,
            "knowledge_index_version": self._index_version,
            "purification_dataset_version": pur_ver,
            "water_quality_dataset_version": wq_ver,
            "disclaimer": "Grounded in retrieved purification CSV records; does not replace laboratory validation.",
        }

    def get_status(self) -> Dict[str, Any]:
        self.ensure_indexed()
        return {
            "index_version": self._index_version,
            "purification_dataset_version": self._purification_version,
            "embedding_model_version": self.embedder.model_version,
            "indexed_records_count": len(self._records),
            "last_indexed_at": self._last_indexed_at,
            "last_error": self._last_error,
        }

    def get_versions(self) -> List[Dict[str, Any]]:
        self.ensure_indexed()
        return list(reversed(self._version_history))

    def get_records(self) -> List[Dict[str, Any]]:
        self.ensure_indexed()
        return [
            {
                "record_id": r["record_id"],
                "parameter": r["parameter"],
                "parameter_role": r["parameter_role"],
                "purification_methods": r["purification_methods"],
                "content_hash": r["content_hash"],
            }
            for r in self._records
        ]
