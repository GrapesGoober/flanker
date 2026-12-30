from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from plotnine import (
    aes,
    coord_flip,
    element_blank,
    element_text,
    geom_boxplot,
    ggplot,
    labs,
    scale_x_discrete,
    scale_y_log10,
    theme,
    theme_minimal,
)
from tree_experiments.models import (
    GameTreeResult,
    StateKey,
    TreeExperimentSetConfig,
)


@dataclass
class _AggregatedTreeResults:
    average_runtime: float
    sd_runtime: float
    average_tree_size: float
    sd_tree_size: float


@dataclass
class _AccuracyTreeResults:
    hits: int
    misses: int
    accuracy: float


class TreeVisualizer:
    @staticmethod
    def generate_tree_metrics() -> None:

        experiment_set = TreeVisualizer._get_config(
            config_path="./scripts/configs/tree-experiment-config.json",
        )
        results_root_path = Path("./scripts/outputs/tree-experiment-results/")
        tree_root_folder = results_root_path / "tree-results"
        metrics_table_path = results_root_path / "metrics-table.tex"
        deltas_table_path = results_root_path / "deltas-table.tex"

        all_tree_results = TreeVisualizer._get_tree_test_results(
            experiment_set=experiment_set,
            tree_results_root_folder=tree_root_folder,
        )

        TreeVisualizer._write_tree_metrics(
            experiment_set=experiment_set,
            all_tree_results=all_tree_results,
            metrics_table_path=metrics_table_path,
        )
        TreeVisualizer._write_tree_metrics_deltas(
            experiment_set=experiment_set,
            all_tree_results=all_tree_results,
            deltas_table_path=deltas_table_path,
        )
        TreeVisualizer._plot_metrics_per_tree(
            experiment_set=experiment_set,
            all_tree_results=all_tree_results,
            results_root_path=results_root_path,
        )
        TreeVisualizer._plot_metrics_per_tree_per_map(
            experiment_set=experiment_set,
            all_tree_results=all_tree_results,
            results_root_path=results_root_path,
        )

    @staticmethod
    def _write_tree_metrics(
        experiment_set: TreeExperimentSetConfig,
        all_tree_results: list[GameTreeResult],
        metrics_table_path: Path,
    ) -> None:

        rows: list[dict[str, str | float]] = []
        for tree_method_name in experiment_set.tree_methods:
            tree_results = TreeVisualizer._get_results_of_tree_method(
                all_tree_results=all_tree_results,
                tree_method_name=tree_method_name,
            )

            # Get basic statistic aggregates
            aggregated_results = TreeVisualizer._get_aggregated_tree_results(
                tree_results=tree_results,
            )
            rows.append(
                {
                    "Tree Method": tree_method_name,
                    "Average Runtime (seconds)": aggregated_results.average_runtime,
                    "SD Runtime (seconds)": aggregated_results.sd_runtime,
                    "Average Tree Size (nodes)": aggregated_results.average_tree_size,
                    "SD Tree Size (nodes)": aggregated_results.sd_tree_size,
                }
            )

        TreeVisualizer._write_latex_table(
            df=pd.DataFrame(rows),
            table_path=metrics_table_path,
        )

    @staticmethod
    def _write_tree_metrics_deltas(
        experiment_set: TreeExperimentSetConfig,
        all_tree_results: list[GameTreeResult],
        deltas_table_path: Path,
    ) -> None:

        # Get tree results of all tree methods and compare against ground truth
        ground_truth_results = TreeVisualizer._get_results_of_tree_method(
            all_tree_results=all_tree_results,
            tree_method_name=experiment_set.ground_truth_method,
        )
        rows: list[dict[str, str | int | float]] = []
        for tree_method_name in experiment_set.tree_methods:
            tree_results = TreeVisualizer._get_results_of_tree_method(
                all_tree_results=all_tree_results,
                tree_method_name=tree_method_name,
            )

            # Get the comparison against ground truth
            accuracy_results = TreeVisualizer._get_optimal_action_accuracy(
                testing_tree_results=tree_results,
                ground_truth_results=ground_truth_results,
            )
            rows.append(
                {
                    "Tree Method": tree_method_name,
                    "Hits": accuracy_results.hits,
                    "Misses": accuracy_results.misses,
                    "Accuracy": accuracy_results.accuracy,
                }
            )

        TreeVisualizer._write_latex_table(
            df=pd.DataFrame(rows),
            table_path=deltas_table_path,
        )

    @staticmethod
    def _write_latex_table(df: pd.DataFrame, table_path: Path) -> None:
        # NOTE: check docs for .latex(), there are some notes on Styler and jinja.
        # jinja2 is a dependency requirement, and Styler is recommended. Will read later.
        latex_table = df.to_latex(index=False, float_format="%.2f")
        for rule in ("\\toprule", "\\midrule", "\\bottomrule"):
            latex_table = latex_table.replace(rule, "\\hline")
        table_path.write_text(latex_table, encoding="utf-8")

    @staticmethod
    def _plot_metrics_per_tree(
        experiment_set: TreeExperimentSetConfig,
        all_tree_results: list[GameTreeResult],
        results_root_path: Path,
    ) -> None:
        """
        Plots search sizes and search times, one figure each and one row per tree.
        """

        search_size_plot_path = results_root_path / "search-sizes-box-plot.png"
        search_time_plot_path = results_root_path / "search-times-box-plot.png"

        # The plots should put the ground truth method up top
        ground_truth_method = experiment_set.ground_truth_method
        tree_methods_listing_order = sorted(experiment_set.tree_methods)
        tree_methods_listing_order.remove(ground_truth_method)
        tree_methods_listing_order.insert(0, ground_truth_method)

        # Get the metrics per tree method
        search_sizes_per_tree: dict[str, list[int]] = {}
        search_times_per_tree: dict[str, list[float]] = {}
        for tree_method_name in experiment_set.tree_methods:
            tree_results = TreeVisualizer._get_results_of_tree_method(
                all_tree_results=all_tree_results,
                tree_method_name=tree_method_name,
            )
            search_sizes_per_tree[tree_method_name] = [
                result.tree_result.tree_size_nodes for result in tree_results
            ]
            search_times_per_tree[tree_method_name] = [
                result.tree_result.action_runtime_seconds for result in tree_results
            ]

        # Plot the metrics
        search_size_plot = TreeVisualizer._get_box_plots(
            tree_methods_results=search_sizes_per_tree,
            metric_label="Tree size (number of nodes)",
            tree_methods_listing_order=tree_methods_listing_order,
        )
        search_times_plot = TreeVisualizer._get_box_plots(
            tree_methods_results=search_times_per_tree,
            metric_label="Search time (seconds)",
            tree_methods_listing_order=tree_methods_listing_order,
        )
        search_size_plot.save(search_size_plot_path, dpi=150, verbose=False)
        search_times_plot.save(search_time_plot_path, dpi=150, verbose=False)

    @staticmethod
    def _plot_metrics_per_tree_per_map(
        experiment_set: TreeExperimentSetConfig,
        all_tree_results: list[GameTreeResult],
        results_root_path: Path,
    ) -> None:
        """
        Plots search sizes and search time, one figure per tree and one row per map.
        """
        for tree_method_name in experiment_set.tree_methods:
            # Plot metrics per map
            search_sizes_per_map: dict[str, list[int]] = {
                map_name: [
                    result.tree_result.tree_size_nodes
                    for result in all_tree_results
                    if result.tree_key.tree_method_name == tree_method_name
                    and result.tree_key.state_key.map_name == map_name
                ]
                for map_name in experiment_set.maps
            }
            tree_search_size_plot = TreeVisualizer._get_box_plots(
                tree_methods_results=search_sizes_per_map,
                metric_label=f"Tree size for {tree_method_name} (number of nodes)",
                tree_methods_listing_order=experiment_set.maps,
            )
            tree_search_size_plot.save(
                results_root_path / f"{tree_method_name}-search-sizes.png",
                dpi=150,
                verbose=False,
            )

            search_times_per_map: dict[str, list[float]] = {
                map_name: [
                    result.tree_result.action_runtime_seconds
                    for result in all_tree_results
                    if result.tree_key.tree_method_name == tree_method_name
                    and result.tree_key.state_key.map_name == map_name
                ]
                for map_name in experiment_set.maps
            }
            tree_search_time_plot = TreeVisualizer._get_box_plots(
                tree_methods_results=search_times_per_map,
                metric_label=f"Search time for {tree_method_name} (seconds)",
                tree_methods_listing_order=experiment_set.maps,
            )
            tree_search_time_plot.save(
                results_root_path / f"{tree_method_name}-search-times.png",
                dpi=150,
                verbose=False,
            )

    @staticmethod
    def _get_config(
        config_path: str,
    ) -> TreeExperimentSetConfig:
        with open(config_path, "r") as f:
            return TreeExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _get_tree_test_results(
        experiment_set: TreeExperimentSetConfig,
        tree_results_root_folder: Path,
    ) -> list[GameTreeResult]:
        """
        Returns the results of all tree methods and all maps.
        """

        # TODO: The tree results are identifiable by its tree key.
        # Perhaps this should be refactored as dict[TreeTaskKey, GameTreeResult].
        # However, that is a huge change. It also means that the more complex
        # querying like "get all results of map-1" or "get all ground truths of state-43"
        # would be finicky as all its appropriate keys have to be build.

        # This constraint could be preferrable to have, but I consider this refactor
        # low priority for now. It might be more than I can chew.

        tree_results: list[GameTreeResult] = []
        for tree_method_name in experiment_set.tree_methods:
            result_path = tree_results_root_folder / f"{tree_method_name}.jsonl"
            with result_path.open("r", encoding="utf-8") as file:
                for line in file:
                    if line.strip():
                        tree_results.append(GameTreeResult.model_validate_json(line))
        return tree_results

    @staticmethod
    def _get_results_of_tree_method(
        all_tree_results: list[GameTreeResult],
        tree_method_name: str,
    ) -> list[GameTreeResult]:
        """
        Returns the results only of the given tree method. Raises if it has no results.
        """

        # TODO: this is a stopgap helper method. The issue is that the list[GameTreeResult]
        # is hard to deal with, even though each result is identifiable by its tree key.
        # So this helper method is just a stopgap linear filtering for this.

        tree_results = [
            result
            for result in all_tree_results
            if result.tree_key.tree_method_name == tree_method_name
        ]
        if not tree_results:
            raise RuntimeError(f"{tree_method_name} is missing!")
        return tree_results

    @staticmethod
    def _get_aggregated_tree_results(
        tree_results: list[GameTreeResult],
    ) -> _AggregatedTreeResults:
        runtimes = [
            result.tree_result.action_runtime_seconds for result in tree_results
        ]
        tree_sizes = [result.tree_result.tree_size_nodes for result in tree_results]

        # Use ddof=1 (Delta Degrees of Freedom) when the dataset is a sample,
        # not full population. Check out numpy .std() docs for details.
        return _AggregatedTreeResults(
            average_runtime=float(np.mean(runtimes)),
            sd_runtime=float(np.std(runtimes, ddof=1)),
            average_tree_size=float(np.mean(tree_sizes)),
            sd_tree_size=float(np.std(tree_sizes, ddof=1)),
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
        hits, misses = 0, 0
        for testing_result in testing_tree_results:
            # Compare the testing result against a ground truth of the same key
            ground_truth = ground_truths_by_state_key[testing_result.tree_key.state_key]
            if testing_result.tree_result.action == ground_truth.tree_result.action:
                hits += 1
            else:
                misses += 1

        total = hits + misses
        accuracy = hits / total
        return _AccuracyTreeResults(
            hits=hits,
            misses=misses,
            accuracy=accuracy,
        )

    @staticmethod
    def _get_box_plots(
        tree_methods_results: dict[str, list[int]] | dict[str, list[float]],
        metric_label: str,
        tree_methods_listing_order: list[str],
    ) -> ggplot:
        """
        Returns box plots of any metric for each tree method in the given order.
        """
        data = pd.DataFrame(
            [
                {"tree_method": tree_method_name, "metric": metric}
                for tree_method_name, metrics in tree_methods_results.items()
                for metric in metrics
            ]
        )
        return (
            ggplot(data, aes(x="tree_method", y="metric"))
            + geom_boxplot(fill="#2a78d6", alpha=0.35, color="#3a3a3a")
            # coord_flip draws the first category at the bottom, so reverse it
            + scale_x_discrete(limits=list(reversed(tree_methods_listing_order)))
            + scale_y_log10()
            + coord_flip()
            + labs(y=metric_label)
            + theme_minimal(base_size=20)
            + theme(
                figure_size=(10, 3),
                axis_title_y=element_blank(),
                axis_title_x=element_text(size=16),
                panel_grid_minor=element_blank(),
                panel_grid_major_y=element_blank(),
            )
        )
