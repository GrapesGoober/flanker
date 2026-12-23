from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from random import seed
from typing import Iterable, Literal

from common.task_pooler import TaskPooler
from common.tree_runner import TreeRunner
from flanker_ai.config_models import SearchPolicyConfig
from flanker_core.gamestate import GameState
from tree_experiments.models import (
    GameTreeResult,
    GameTreeTask,
    StateKey,
    TreeExperimentSetConfig,
    TreeTaskKey,
)
from tree_experiments.state_inputs import StateInputs


class TreeExperiments:

    @staticmethod
    def run_tree_experiments() -> None:
        seed(0)

        experiment_set = TreeExperiments._get_config(
            config_path="./scripts/configs/tree-experiment-config.json",
        )
        results_root_path = Path("./scripts/outputs/tree-experiment-results/")
        tree_root_folder = results_root_path / "tree-results"
        tree_root_folder.mkdir(parents=True, exist_ok=True)
        states_root_folder = results_root_path / "states"
        log_file_path = results_root_path / "run_transposition_experiment.log"

        # Configs parallel-safe logs
        log_lock: LockType = Lock()
        TaskPooler.configure_logging(str(log_file_path), log_lock)

        TaskPooler.log_message("Loading states...")
        state_inputs = StateInputs.load_or_generate_random_states(
            experiment_set=experiment_set,
            states_root_folder=states_root_folder,
        )
        TaskPooler.log_message("States loaded, running trees...")

        tree_tasks = TreeExperiments.get_tree_tasks_if_not_exist(
            state_inputs=state_inputs,
            tree_methods=experiment_set.tree_methods,
            tree_root_folder=tree_root_folder,
            target=experiment_set.target,
        )

        # Local experiment-set gets true parallelism,
        # but cloud experiments gets multi-threadeds
        pool_method = "thread"
        if experiment_set.target == "local":
            pool_method = "process"

        # Run all the tests.
        with TaskPooler.get_pool(
            pool_method=pool_method,
            max_workers=experiment_set.max_workers,
            log_file_path=log_file_path,
            log_lock=log_lock,
        ) as pool:
            results = pool.imap_unordered(
                TreeExperiments._get_game_tree_result,
                tree_tasks,
            )
            for result in results:
                result_path = (
                    tree_root_folder / f"{result.tree_key.tree_method_name}.jsonl"
                )
                with result_path.open("a") as results_file:
                    results_file.write(result.model_dump_json())
                    results_file.write("\n")

        TaskPooler.log_message("Trees Done!")

    @staticmethod
    def get_tree_tasks_if_not_exist(
        state_inputs: dict[StateKey, GameState],
        tree_methods: dict[str, SearchPolicyConfig],
        tree_root_folder: Path,
        target: str | Literal["local"],
    ) -> list[GameTreeTask]:
        """
        Get tree tasks for all state inputs and tree methods.
        Does not generate a task if the exact tree result already exists.
        """

        # Build a set of tree results that has already existed.
        # The tree results are identifiable by its TreeTaskKey
        existing_tasks: set[TreeTaskKey] = {
            result.tree_key
            for tree_method_name in tree_methods.keys()
            for result in TreeExperiments._load_tree_results(
                tree_root_folder / f"{tree_method_name}.jsonl"
            )
        }

        # Generate a new tree task just for the ones not existing
        return [
            GameTreeTask(
                tree_key=tree_key,
                gs=TreeRunner.add_ai_configs(state, tree_method),
                target=target,
            )
            for tree_method_name, tree_method in tree_methods.items()
            for state_key, state in state_inputs.items()
            if (
                tree_key := TreeTaskKey(
                    tree_method_name=tree_method_name,
                    state_key=state_key,
                )
            )
            not in existing_tasks
        ]

    @staticmethod
    def _get_game_tree_result(
        tree_run: GameTreeTask,
    ) -> GameTreeResult:
        TaskPooler.log_message(f"Running {tree_run.tree_key}...")
        match tree_run.target:
            case "local":
                result = TreeRunner.run_tree_task(gs=tree_run.gs)
            case _:

                def _log_error(
                    e: Exception,
                    delay_seconds: int,
                ) -> None:
                    TaskPooler.log_message(f"Tree task request had error {e}")
                    TaskPooler.log_message(
                        f"Rerunning {tree_run.tree_key} in {delay_seconds} seconds..."
                    )

                result = TreeRunner.run_tree_task_api_call(
                    gs=tree_run.gs,
                    target_url=tree_run.target,
                    on_error_callback=_log_error,
                )

        TaskPooler.log_message(f"Finished {tree_run.tree_key}...")
        return GameTreeResult(
            tree_key=tree_run.tree_key,
            tree_result=result,
        )

    @staticmethod
    def _load_tree_results(
        result_path: Path,
    ) -> Iterable[GameTreeResult]:
        """
        Returns tree results from file, none if exists.
        """
        if not result_path.exists():
            return
        with result_path.open("r") as results_file:
            for line in results_file:
                if not line.strip():
                    continue
                yield GameTreeResult.model_validate_json(line)

    @staticmethod
    def _get_config(config_path: str) -> TreeExperimentSetConfig:
        with open(config_path, "r") as f:
            return TreeExperimentSetConfig.model_validate_json(f.read())
