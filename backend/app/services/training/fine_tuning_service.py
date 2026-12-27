"""Supervised fine-tuning pre-flight, honest blocked status, and RAG evaluation."""

import ctypes
import importlib.util
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.chatbot.rag_service import INSUFFICIENT_EVIDENCE_MSG, RAGKnowledgeService
from app.services.data_manager import CentralDataManager
from app.services.training.dataset_builder import TRAINING_DATA_DIR, QADatasetBuilder


def _get_total_ram_gb() -> float:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        return round(stat.ullTotalPhys / (1024 ** 3), 2)
    except Exception:
        return 0.0


class FineTuningService:
    """Manages supervised fine-tuning readiness, honest execution/blocking, and model registry."""

    BASE_MODEL_CANDIDATE = "Qwen/Qwen2.5-0.5B-Instruct (LoRA PEFT candidate)"

    def __init__(self, data_manager: CentralDataManager, rag_service: RAGKnowledgeService) -> None:
        self.data_manager = data_manager
        self.rag_service = rag_service
        self._last_training_attempt: Optional[Dict[str, Any]] = None
        self._approved_models: List[Dict[str, Any]] = [
            {
                "model_version": "rag-tfidf-v1.0.0",
                "type": "RAG_retrieval_pipeline",
                "status": "active",
                "base_model": "TfidfDenseEmbedder + Grounded Synthesis",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        ]

    def inspect_environment(self) -> Dict[str, Any]:
        ram_gb = _get_total_ram_gb()
        deps = {
            pkg: (importlib.util.find_spec(pkg) is not None)
            for pkg in ("torch", "transformers", "peft", "datasets")
        }
        gpu_available = False
        if deps["torch"]:
            try:
                import torch
                gpu_available = bool(torch.cuda.is_available())
            except Exception:
                gpu_available = False

        missing_deps = [k for k, v in deps.items() if not v]
        can_train_lora = gpu_available and len(missing_deps) == 0 and ram_gb >= 12.0

        return {
            "total_ram_gb": ram_gb,
            "gpu_available": gpu_available,
            "dependencies": deps,
            "missing_dependencies": missing_deps,
            "can_execute_lora_finetuning": can_train_lora,
            "recommended_environment": (
                "Python 3.11 + PyTorch CUDA + transformers + peft (LoRA) on an NVIDIA GPU (>=16 GB VRAM) "
                "or Google Colab/cloud GPU without WSL2."
            ),
        }

    def prepare_dataset(self) -> Dict[str, Any]:
        return QADatasetBuilder(self.data_manager).build_and_split()

    def start_training(self) -> Dict[str, Any]:
        manifest = self.prepare_dataset()
        env = self.inspect_environment()

        if not env["can_execute_lora_finetuning"]:
            attempt = {
                "status": "training_blocked",
                "attempted_at": datetime.now(timezone.utc).isoformat(),
                "base_model": self.BASE_MODEL_CANDIDATE,
                "training_dataset_version": manifest["training_dataset_version"],
                "training_examples": manifest["splits"]["train"]["examples"],
                "validation_examples": manifest["splits"]["validation"]["examples"],
                "test_examples": manifest["splits"]["test"]["examples"],
                "reason": (
                    f"Supervised LoRA fine-tuning blocked on current Windows host: "
                    f"RAM={env['total_ram_gb']} GB, GPU={env['gpu_available']}, "
                    f"missing dependencies={env['missing_dependencies']}."
                ),
                "recommended_environment": env["recommended_environment"],
                "training_loss": None,
                "validation_loss": None,
                "checkpoint_created": False,
                "last_successful_training_time": None,
            }
            self._last_training_attempt = attempt
            return attempt

        # If a GPU environment with torch/transformers/peft is ever provided, real training hooks go here.
        return {"status": "training_blocked", "reason": "No training runner configured."}

    def evaluate_rag_on_test_split(self) -> Dict[str, Any]:
        """Evaluate actual RAG retrieval & grounding on the held-out test Q&A split."""
        manifest = self.prepare_dataset()
        ds_dir = TRAINING_DATA_DIR / manifest["training_dataset_version"]
        test_items: List[Dict[str, Any]] = []
        with open(ds_dir / "test.jsonl", "r", encoding="utf-8") as f:
            for line in f:
                test_items.append(json.loads(line))

        hits_at_4 = 0
        grounded_citations = 0
        sample_outputs: List[Dict[str, Any]] = []

        for item in test_items:
            res = self.rag_service.answer_question(item["question"], top_k=4)
            cited_params = [c["parameter"] for c in res["citations"]]
            if item["source_parameter"] in cited_params:
                hits_at_4 += 1
            if len(res["citations"]) > 0 and not res["insufficient_evidence"]:
                grounded_citations += 1
            if len(sample_outputs) < 3:
                sample_outputs.append({
                    "question": item["question"],
                    "expected_parameter": item["source_parameter"],
                    "retrieved_top_parameters": cited_params,
                    "insufficient_evidence": res["insufficient_evidence"],
                })

        # Also test out-of-domain rejection
        ood = self.rag_service.answer_question("What is the stock price of Bitcoin in 2030?", top_k=4)
        ood_rejected = ood["insufficient_evidence"] and ood["answer"] == INSUFFICIENT_EVIDENCE_MSG

        n_test = max(1, len(test_items))
        return {
            "rag_evaluation": {
                "test_split_size": len(test_items),
                "recall_at_4": round(hits_at_4 / n_test, 4),
                "citation_grounding_rate": round(grounded_citations / n_test, 4),
                "out_of_domain_rejection_passed": ood_rejected,
                "sample_test_results": sample_outputs,
            },
            "fine_tuned_model_evaluation": {
                "status": "blocked_awaiting_training",
                "reason": "No fine-tuned checkpoint exists because LoRA training is blocked on this CPU-only host.",
            },
        }

    def get_status(self) -> Dict[str, Any]:
        env = self.inspect_environment()
        return {
            "environment": env,
            "last_training_attempt": self._last_training_attempt,
            "last_successful_training_time": None,
            "rag_index_version": self.rag_service.get_status()["index_version"],
            "note": "RAG indexing and supervised fine-tuning are strictly separate processes.",
        }

    def list_models(self) -> List[Dict[str, Any]]:
        return self._approved_models

    def get_model(self, model_version: str) -> Optional[Dict[str, Any]]:
        return next((m for m in self._approved_models if m["model_version"] == model_version), None)
