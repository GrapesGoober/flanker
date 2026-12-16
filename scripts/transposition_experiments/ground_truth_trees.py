from pathlib import Path

from common.task_pooler import TaskPooler
from common.tree_runner import TreeRunner
from flanker_core.gamestate import GameState
from transposition_experiments.transposition_experiment_models import (
    GroundTruthTreeResult,
    GroundTruthTreeTask,
    StateKey,
    TranspositionExperimentSetConfig,
)


class GroundTruthTrees:
    @staticmethod
    def get_needed_tree_tasks(
        experiment_set: TranspositionExperimentSetConfig,
        states: dict[StateKey, GameState],
        tree_results_file: Path,
    ) -> list[GroundTruthTreeTask]:
        """
        Returns tree tasks that do not yet have any results.
        """

        # Grab existing tree results.
        tree_results = GroundTruthTrees.get_tree_results(
            tree_results_file,
        )

        # Create a new tree task for any state key without tree result.
        tree_tasks: list[GroundTruthTreeTask] = []
        for state_key, state in states.items():
            if state_key in tree_results.keys():
                continue
            tree_tasks.append(
                GroundTruthTreeTask(
                    state_key=state_key,
                    state=TreeRunner.add_ai_configs(
                        state, experiment_set.game_tree_method
                    ),
                    target=experiment_set.target,
                )
            )
        return tree_tasks

    @staticmethod
    def run_tree_task(
        tree_task: GroundTruthTreeTask,
    ) -> GroundTruthTreeResult:
        TaskPooler.log_message(f"Running tree {tree_task.state_key}...")
        match tree_task.target:
            case "local":
                result = TreeRunner.run_tree_task(
                    gs=tree_task.state,
                )
            case _:

                def _log_error(
                    e: Exception,
                    delay_seconds: int,
                ) -> None:
                    TaskPooler.log_message(
                        f"Tree task request {tree_task.state_key} had error {e}"
                    )
                    TaskPooler.log_message(
                        f"Rerunning {tree_task.state_key} in {delay_seconds} seconds..."
                    )

                result = TreeRunner.run_tree_task_api_call(
                    gs=tree_task.state,
                    target_url=tree_task.target,
                    on_error_callback=_log_error,
                )
        TaskPooler.log_message(f"Tree {tree_task.state_key} done!")
        return GroundTruthTreeResult(
            state_key=tree_task.state_key,
            payoff_value=result.payoff_value,
        )

    @staticmethod
    def get_tree_results(
        tree_results_file: Path,
    ) -> dict[StateKey, GroundTruthTreeResult]:
        """
        Returns existing tree results keyed by their state key, if file exists.
        """
        tree_results: dict[StateKey, GroundTruthTreeResult] = {}

        if not tree_results_file.exists():
            return tree_results

        with tree_results_file.open("r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    tree_result = GroundTruthTreeResult.model_validate_json(line)
                    tree_results[tree_result.state_key] = tree_result
        return tree_results
