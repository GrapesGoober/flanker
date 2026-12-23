from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from tree_experiments.models import (
    GameTreeResult,
    StateKey,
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
        tree_root_folder = results_root_path / "tree-results"

        # Get tree results of all tree methods and compare against ground truth
        ground_truth_results = list(
            TreeVisualizer._get_tree_test_results(
                tree_method_name=experiment_set.ground_truth_method,
                tree_results_root_folder=tree_root_folder,
            )
        )
        for tree_method_name in experiment_set.tree_methods:
            tree_results = list(
                TreeVisualizer._get_tree_test_results(
                    tree_method_name=tree_method_name,
                    tree_results_root_folder=tree_root_folder,
                )
            )
            if not tree_results:
                print(f"{tree_method_name}: no results")
                print()
                continue

            # Print basic statistic aggregates
            aggregated_results = TreeVisualizer._get_aggregated_tree_results(
                tree_results=tree_results,
            )
            print(f"{tree_method_name}")
            print(
                f"average runtime = {aggregated_results.average_runtime:.2f} seconds, "
            )
            print(
                f"average tree size = {aggregated_results.average_tree_size:.2f} nodes"
            )

            # Print the comparison against ground truth
            accuracy_results = TreeVisualizer._get_optimal_action_accuracy(
                testing_tree_results=tree_results,
                ground_truth_results=ground_truth_results,
            )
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
        tree_method_name: str,
        tree_results_root_folder: Path,
    ) -> Iterable[GameTreeResult]:
        result_path = tree_results_root_folder / f"{tree_method_name}.jsonl"
        with result_path.open("r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    result = GameTreeResult.model_validate_json(line)
                    yield result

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
        testing_tree_results: list[GameTreeResult],
        ground_truth_results: list[GameTreeResult],
    ) -> _AccuracyTreeResults:
        """
        Compares the optimal actions of the testing tree results against
        their ground truth tree results with the same state key.
        """
        # Both lists must cover exactly the same state keys
        testing_state_keys: set[StateKey] = {
            result.tree_key.state_key for result in testing_tree_results
        }
        ground_truth_state_keys: set[StateKey] = {
            result.tree_key.state_key for result in ground_truth_results
        }
        if testing_state_keys != ground_truth_state_keys:
            raise ValueError(
                "Testing and ground truth results must contain the same states."
            )

        # Count how often the testing action matches the ground truth action
        ground_truths_by_state_key: dict[StateKey, GameTreeResult] = {
            result.tree_key.state_key: result for result in ground_truth_results
        }
        accuracy = _AccuracyTreeResults(hits=0, misses=0)
        for testing_result in testing_tree_results:
            # Compare the testing result against a ground truth of the same key
            ground_truth = ground_truths_by_state_key[testing_result.tree_key.state_key]
            if testing_result.tree_result.action == ground_truth.tree_result.action:
                accuracy.hits += 1
            else:
                accuracy.misses += 1
        return accuracy
