# Constraint Satisfaction Design — Algorithm 4

**Module**: `app/services/ai/constraint_satisfaction.py` (`ConstraintSatisfactionService`, `csp-v1.0.0`)  
**Endpoint**: `POST /api/ai/constraint-satisfaction`

## 1. Declarative Constraints
1. **Verified Contaminant Matching**: Retrieves `Purification_Methods`, `Purification_Substances`, `Treatment_Conditions`, and `Treatment_Notes_and_Limitations` only for parameters that exceeded configured criteria.
2. **Scale Constraint (`household` vs. `community`)**: Excludes specialist/hazardous-residual contaminants (`Arsenic`, `Cadmium`, `Chromium (total)`, `Mercury`, `Lead`, `Nickel`, `Uranium`) at `household` scale, logging an unsatisfied constraint explanation.
3. **Sequencing Constraint**: Enforces upstream clarification/filtration before disinfection when microbial indicators exceed limits and `Turbidity > 1 NTU` or is unmeasured.

## 2. Limitations
- Does not invent chemical dosages, contact times, or removal percentages.
