"""Algorithm 5: Genetic Algorithm (GA) purification optimization framework."""

import random
from typing import Any, Dict, List, Optional

from app.services.ai.constraint_satisfaction import ConstraintSatisfactionService
from app.services.data_manager import CentralDataManager


class GeneticAlgorithmService:
    """Modular GA optimizer; returns explicit unavailable status when quantitative inputs are absent."""

    MODEL_VERSION = "ga-v1.0.0"

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager
        self.csp = ConstraintSatisfactionService(data_manager)

    def run(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
        stage_cost_table: Optional[Dict[str, float]] = None,
        stage_efficiency_table: Optional[Dict[str, float]] = None,
        population_size: int = 20,
        generations: int = 25,
    ) -> Dict[str, Any]:
        csp_res = self.csp.run(source_id=source_id, observation_id=observation_id, scale="community")
        feasible = csp_res["result"]["feasible_treatment_options"]

        # Strict honesty: the supplied CSV omits universal dosages, contact times, costs, and efficiencies.
        if not stage_cost_table or not stage_efficiency_table:
            return {
                "algorithm": "Genetic Algorithm",
                "status": "unavailable",
                "model_version": self.MODEL_VERSION,
                "source_id": csp_res["source_id"],
                "observation_id": csp_res["observation_id"],
                "result": {
                    "optimization_executed": False,
                    "required_inputs_missing": [
                        "validated_stage_cost_table",
                        "validated_stage_removal_efficiency_table",
                    ],
                    "candidate_parameters_from_csp": [f["parameter"] for f in feasible],
                },
                "evidence_and_explanations": [
                    "Genetic Algorithm framework is implemented (selection, crossover, mutation, feasibility preservation), "
                    "but optimization was not executed because validated quantitative stage cost and removal-efficiency inputs were not provided."
                ],
                "limitations_and_warnings": [
                    "The supplied purification reference CSV explicitly states no universal dose or contact time is specified without bench/pilot testing. "
                    "In accordance with project rules, no synthetic costs or efficiencies were manufactured."
                ],
            }

        if not feasible:
            return {
                "algorithm": "Genetic Algorithm",
                "status": "unavailable",
                "model_version": self.MODEL_VERSION,
                "source_id": csp_res["source_id"],
                "observation_id": csp_res["observation_id"],
                "result": {"optimization_executed": False, "reason": "No exceeded parameters requiring treatment optimization."},
                "evidence_and_explanations": ["No feasible contaminant-removal stages required by CSP."],
                "limitations_and_warnings": [],
            }

        # Run evolutionary optimization over provided validated stage tables
        stages = list(stage_cost_table.keys())
        n_stages = len(stages)
        rng = random.Random(42)

        def fitness(chrom: List[int]) -> float:
            if sum(chrom) == 0:
                return -1e6
            total_cost = sum(stage_cost_table[stages[i]] for i in range(n_stages) if chrom[i])
            avg_eff = sum(stage_efficiency_table.get(stages[i], 0.0) for i in range(n_stages) if chrom[i]) / sum(chrom)
            return avg_eff - 0.01 * total_cost

        pop = [[rng.randint(0, 1) for _ in range(n_stages)] for _ in range(population_size)]
        for p in pop:
            if sum(p) == 0:
                p[rng.randrange(n_stages)] = 1

        for _ in range(generations):
            scored = sorted(pop, key=fitness, reverse=True)
            next_pop = scored[:2]  # elitism
            while len(next_pop) < population_size:
                p1 = max(rng.sample(scored, 3), key=fitness)
                p2 = max(rng.sample(scored, 3), key=fitness)
                cut = rng.randint(1, max(1, n_stages - 1)) if n_stages > 1 else 1
                child = p1[:cut] + p2[cut:]
                for i in range(n_stages):
                    if rng.random() < 0.1:
                        child[i] = 1 - child[i]
                if sum(child) == 0:
                    child[rng.randrange(n_stages)] = 1
                next_pop.append(child)
            pop = next_pop

        best = max(pop, key=fitness)
        selected_stages = [stages[i] for i in range(n_stages) if best[i]]
        return {
            "algorithm": "Genetic Algorithm",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": csp_res["source_id"],
            "observation_id": csp_res["observation_id"],
            "result": {
                "optimization_executed": True,
                "generations": generations,
                "population_size": population_size,
                "selected_stages": selected_stages,
                "best_fitness": round(fitness(best), 4),
            },
            "evidence_and_explanations": [
                f"Executed tournament selection, single-point crossover, and bit-flip mutation over {generations} generations using user-supplied stage cost and efficiency tables."
            ],
            "limitations_and_warnings": [
                "Optimization quality depends strictly on the validity of the supplied stage cost and efficiency tables."
            ],
        }
