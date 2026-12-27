# Bayesian Network Design — Algorithm 2

**Module**: `app/services/ai/bayesian_network.py` (`BayesianNetworkService`, `bn-v1.0.0`)  
**Endpoint**: `POST /api/ai/bayesian-network`

## 1. Network Structure & Learning
Models probabilistic relationships across six well-populated core variables:
- `Water_Type` → `pH_State`, `EC_State`, `Alkalinity_State`
- `EC_State` → `Chloride_State`, `Hardness_State`
- `Alkalinity_State` → `Hardness_State`

Conditional Probability Tables (CPTs) are learned from complete-case records (`Groundwater` and `Surface water`) using **BDeu smoothing** (`equivalent_sample_size = 10`). Supports `pgmpy` (`VariableElimination`) with a pure-NumPy BDeu fallback if OS Application Control blocks `sklearn` Cython extensions.

## 2. Observed vs. Inferred Distinction & Limitations
- Observed states for the queried source (or custom `evidence`) are held fixed; posteriors are inferred **only** for unobserved nodes.
- Sparse parameters (>85% missingness such as `Fecal Coliform`, `Arsenic`, `Cadmium`, `Mercury`, `DO`, `BOD`) are explicitly excluded so CPTs are never fabricated.
