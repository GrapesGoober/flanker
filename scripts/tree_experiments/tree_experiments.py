from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from random import seed

from common.scene_utils import SceneUtils
from common.task_pooler import TaskPooler
from common.tree_runner import TreeRunner
from tree_experiments.tree_experiment_models import (
    GameTreeRun,
    TreeExperimentSetConfig,
)


class TreeExperiments:

    @staticmethod
    def run_tree_experiments() -> None:
        seed(0)

        experiment_set = TreeExperiments._get_config(
            config_path="./scripts/configs/tree-experiment-config.json",
        )
        results_root_path = Path("./scripts/outputs/tree-experiment-results/")

        # Configs parallel-safe logs
        log_file_path = results_root_path / "run_transposition_experiment.log"
        log_lock: LockType = Lock()
        TaskPooler.configure_logging(str(log_file_path), log_lock)

        state_inputs_path = results_root_path / "states"

        TaskPooler.log_message("Loading states...")
        map_gs = SceneUtils.get_game_state(scene_names=[experiment_set.map])
        state_inputs = TreeRunner.load_or_generate_random_states(
            map_gs=map_gs,
            states_path=state_inputs_path / experiment_set.map,
            n_states=experiment_set.target_n_tests,
        )
        TaskPooler.log_message("States loaded, running trees...")

        tree_tasks = [
            GameTreeRun(
                tree_task=tree_task,
                target=experiment_set.target,
            )
            for tree_task in TreeRunner.get_tree_tasks_if_not_exist(
                state_inputs,
                experiment_set.tree_methods,
                results_root_path,
            )
        ]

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
                TreeRunner.record_tree_test_result(
                    tree_name=result.tree_name,
                    result=result,
                    results_root_path=results_root_path,
                )

        TaskPooler.log_message("Trees Done!")

    @staticmethod
    def _get_game_tree_result(
        tree_run: GameTreeRun,
    ) -> TreeRunner.TreeResult:
        TaskPooler.log_message(
            f"Running {tree_run.tree_task.tree_name} "
            f"for {tree_run.tree_task.state_name}..."
        )
        match tree_run.target:
            case "local":
                result = TreeRunner.run_tree_task(
                    tree_task=tree_run.tree_task,
                )
            case _:
                result = TreeRunner.run_tree_task_api_call(
                    tree_task=tree_run.tree_task,
                    target_url=tree_run.target,
                    logging_callback=TaskPooler.log_message,
                )

        TaskPooler.log_message(
            f"Finished {tree_run.tree_task.tree_name}"
            f" for {tree_run.tree_task.state_name}..."
        )
        return result

    @staticmethod
    def _get_config(config_path: str) -> TreeExperimentSetConfig:
        with open(config_path, "r") as f:
            return TreeExperimentSetConfig.model_validate_json(f.read())
