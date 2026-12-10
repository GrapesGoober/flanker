from copy import deepcopy
from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from random import seed

from common.task_pooler import TaskPooler
from common.tree_runner import TreeRunner
from flanker_ai.config_models import AiConfigComponent, SearchPolicyConfig
from flanker_core.gamestate import GameState
from flanker_core.models.components import InitiativeState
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

        TaskPooler.log_message("Generating states...")
        state_inputs = TreeRunner.load_or_generate_state_inputs(
            map_name=experiment_set.map,
            states_path=state_inputs_path,
            n_states=experiment_set.target_n_tests,
        )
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
                TreeExperiments._record_tree_test_result(
                    tree_name=result.tree_name,
                    result=result,
                    results_root_path=results_root_path,
                )

    @staticmethod
    def _get_game_tree_result(
        tree_run: GameTreeRun,
    ) -> TreeRunner.TreeResult:

        TaskPooler.log_message(
            f"Running {tree_run.tree_task.tree_name} for {tree_run.tree_task.state_name}..."
        )
        gs = deepcopy(tree_run.tree_task.gs)
        TreeExperiments._add_ai_configs(gs, tree_run.tree_task.tree_method)
        match tree_run.target:
            case "local":
                result = TreeRunner.get_tree_results(
                    tree_task=tree_run.tree_task,
                )
                TaskPooler.log_message(
                    f"Finished {tree_run.tree_task.tree_name}"
                    f" for {tree_run.tree_task.state_name}..."
                    f"\n"
                    f"tree took {result.action_runtime_seconds} seconds"
                    f" and {result.tree_size_nodes} nodes"
                )
                return result
            case _:
                raise NotImplementedError()

    @staticmethod
    def _record_tree_test_result(
        tree_name: str,
        result: TreeRunner.TreeResult,
        results_root_path: Path,
    ) -> None:
        result_path = results_root_path / f"{tree_name}.jsonl"
        with result_path.open("a") as results_file:
            results_file.write(result.model_dump_json())
            results_file.write("\n")

    @staticmethod
    def _get_config(config_path: str) -> TreeExperimentSetConfig:
        with open(config_path, "r") as f:
            return TreeExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _add_ai_configs(
        gs: GameState,
        ai_config: SearchPolicyConfig,
    ) -> None:
        gs.add_entity(
            AiConfigComponent(
                faction=InitiativeState.Faction.BLUE,
                config=ai_config,
            ),
        )
        gs.add_entity(
            AiConfigComponent(
                faction=InitiativeState.Faction.RED,
                config=ai_config,
            ),
        )
