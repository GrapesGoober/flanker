from pathlib import Path
from typing import Iterable

from tree_experiments.tree_experiment_models import (
    GameTreeTaskResult,
    TreeExperimentSetConfig,
)


class TreeVisualizer:
    @staticmethod
    def print_tree_metrics() -> None:

        experiment_set = TreeVisualizer._get_config(
            config_path="./scripts/configs/tree-experiment-config.json",
        )
        results_root_path = Path("./scripts/outputs/tree-experiment-results/")

        for tree_name in experiment_set.tree_methods:
            tree_results = list(
                TreeVisualizer._get_tree_test_results(
                    tree_name=tree_name,
                    results_root_path=results_root_path,
                )
            )
            if not tree_results:
                print(f"{tree_name}: no results")
                continue

            average_runtime = sum(
                result.action_runtime_seconds for result in tree_results
            ) / len(tree_results)
            average_tree_size = sum(
                result.tree_size_nodes for result in tree_results
            ) / len(tree_results)
            print(f"{tree_name}")
            print(f"average runtime = {average_runtime} seconds, ")
            print(f"average tree size = {average_tree_size} nodes")

    @staticmethod
    def _get_config(
        config_path: str,
    ) -> TreeExperimentSetConfig:
        with open(config_path, "r") as f:
            return TreeExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _get_tree_test_results(
        tree_name: str,
        results_root_path: Path,
    ) -> Iterable[GameTreeTaskResult]:
        result_path = results_root_path / f"{tree_name}.jsonl"
        with result_path.open("r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    yield GameTreeTaskResult.model_validate_json(line)
