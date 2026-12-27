# Treatment Compatibility & Multi-Contaminant Design — AquaSense AI (Phase 6)

**Modules**: `ConstraintSatisfactionService` + `PurificationRecommendationService`

## 1. Multi-Contaminant & Compatibility Checks
- **Scale Constraint (`household` vs. `community`)**: Excludes specialist/hazardous-residual contaminants (`Arsenic`, `Cadmium`, `Chromium (total)`, `Mercury`, `Lead`, `Nickel`, `Uranium`) at `household` scale with explicit unsatisfied-constraint explanations.
- **Turbidity-Before-Disinfection Sequencing**: Flags required upstream clarification/filtration whenever microbial indicators (`Thermotolerant (Faecal) Coliform`, `Total Coliform`) exceed limits and `Turbidity > 1 NTU` or is unmeasured.
- **pH & Competing-Ion Sequencing**: When `pH` exceeds criteria alongside other contaminants, notes that pH neutralization affects coagulation, adsorption, and disinfection efficacy.
- **No Unvalidated Plant Design**: Does not assemble unverified chemical combinations or invent treatment-plant sizing.
