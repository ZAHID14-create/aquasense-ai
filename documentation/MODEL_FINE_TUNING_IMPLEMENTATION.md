# Model Fine-Tuning Implementation — AquaSense AI (Phase 7)

**Module**: `backend/app/services/training/fine_tuning_service.py` (`FineTuningService`)

## 1. Hardware & Environment Inspection
Inspected on this Windows host before training:
- **Total RAM**: `11.23 GB`
- **GPU / VRAM**: None detected (`gpu_available: false`)
- **Packages (`torch`, `transformers`, `peft`, `datasets`)**: Not installed (`missing_dependencies`)
- **OS Policy**: Windows Application Control blocks untrusted native Cython/Numba DLLs; WSL2 is excluded per project rules.

## 2. Honest Execution Status: `training_blocked`
Because a GPU and `torch`/`transformers`/`peft` are unavailable on this `11.23 GB` CPU-only host, `POST /api/chat/training/start` prepares and validates the leakage-free Q&A splits and honestly returns **`status: "training_blocked"`** (`checkpoint_created: false`, `training_loss: null`, `validation_loss: null`), without creating any fake checkpoints or loss curves.

**Recommended Target Environment**: Python 3.11 + PyTorch CUDA + `transformers` + `peft` (LoRA) on an NVIDIA GPU (`>=16 GB VRAM`) or cloud GPU notebook (no WSL2 required).
