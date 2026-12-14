from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from tree_experiments.tree_experiment_models import (
    GameTreeResult,
    TreeExperimentSetConfig,
)


@dataclass
class _AggregatedTreeResults:
    average_runtime: float
    average_tree_size: float


@dataclass
class _AccuracyTreeResults:
    hits: int
    misses: int


class TreeVisualizer:
    @staticmethod
    def print_tree_metrics() -> None:

        experiment_set = TreeVisualizer._get_config(
            config_path="./scripts/configs/tree-experiment-config.json",
        )
        results_root_path = Path("./scripts/outputs/tree-experiment-results/")

        # Get the ground truth
        ground_truth_results = {
            state_name: result
            for state_name, result in TreeVisualizer._get_tree_test_results(
                tree_name=experiment_set.ground_truth_method,
                results_root_path=results_root_path,
            )
        }

        for tree_name in experiment_set.tree_methods:
            tree_results = {
                state_name: result
                for state_name, result in TreeVisualizer._get_tree_test_results(
                    tree_name=tree_name,
                    results_root_path=results_root_path,
                )
            }
            if not tree_results:
                print(f"{tree_name}: no results")
                print()
                continue

            aggregated_results = TreeVisualizer._get_aggregated_tree_results(
                tree_results=list(tree_results.values()),
            )
            accuracy_results = TreeVisualizer._get_optimal_action_accuracy(
                testing_tree_results=tree_results,
                ground_truth_results=ground_truth_results,
            )
            print(f"{tree_name}")
            print(f"average runtime = {aggregated_results.average_runtime} seconds, ")
            print(f"average tree size = {aggregated_results.average_tree_size} nodes")
            print(
                f"optimal action accuracy = {accuracy_results.hits} hits, "
                f"{accuracy_results.misses} misses"
            )
            print()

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
    ) -> Iterable[tuple[str, GameTreeResult]]:
        result_path = results_root_path / f"{tree_name}.jsonl"
        with result_path.open("r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    result = GameTreeResult.model_validate_json(line)
                    yield result.state_name, result

    @staticmethod
    def _get_aggregated_tree_results(
        tree_results: list[GameTreeResult],
    ) -> _AggregatedTreeResults:
        average_runtime = float(
            np.mean(
                [result.tree_result.action_runtime_seconds for result in tree_results]
            )
        )
        average_tree_size = float(
            np.mean([result.tree_result.tree_size_nodes for result in tree_results])
        )
        return _AggregatedTreeResults(
            average_runtime=average_runtime,
            average_tree_size=average_tree_size,
        )

    @staticmethod
    def _get_optimal_action_accuracy(
        testing_tree_results: dict[str, GameTreeResult],
        ground_truth_results: dict[str, GameTreeResult],
    ) -> _AccuracyTreeResults:
        if testing_tree_results.keys() != ground_truth_results.keys():
            raise ValueError(
                "Testing and ground truth results must contain the same states."
            )

        accuracy = _AccuracyTreeResults(hits=0, misses=0)
        for state_name, testing_result in testing_tree_results.items():
            if (
                testing_result.tree_result.action
                == ground_truth_results[state_name].tree_result.action
            ):
                accuracy.hits += 1
            else:
                accuracy.misses += 1
        return accuracy
