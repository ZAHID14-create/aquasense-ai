# Genetic Algorithm Design — Algorithm 5

**Module**: `app/services/ai/genetic_algorithm.py` (`GeneticAlgorithmService`, `ga-v1.0.0`)  
**Endpoint**: `POST /api/ai/genetic-algorithm`

## 1. Evolutionary Framework
- **Chromosome**: Binary vector over candidate treatment stages.
- **Operators**: Elitism (top 2), tournament selection ($k=3$), single-point crossover, bit-flip mutation ($p=0.1$), and non-empty feasibility repair.
- **Objective Function**: Maximizes average stage removal efficiency minus weighted stage cost.

## 2. Honest Unavailable-Data Handling
- The supplied purification CSV explicitly states that no universal dose or contact time is specified without bench/pilot testing, and contains no quantitative stage cost or removal-efficiency tables.
- Therefore, when `stage_cost_table` and `stage_efficiency_table` are not supplied by the caller, `GeneticAlgorithmService` returns **`status: "unavailable"`** (`optimization_executed: false`) and lists the missing optimization inputs rather than manufacturing fake treatment plans.
