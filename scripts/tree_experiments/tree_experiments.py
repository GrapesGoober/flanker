from copy import deepcopy
from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from random import seed

from common.task_pooler import TaskPooler
from common.tree_runner import TreeRunner
from flanker_ai.ai_system import AiSystem
from flanker_ai.config_models import AiConfigComponent, SearchPolicyConfig
from flanker_core.gamestate import GameState
from flanker_core.models.components import InitiativeState
from flanker_core.systems.action_system import ActionSystem
from tree_experiments.action_mapper import ActionMapper
from tree_experiments.tree_experiment_models import (
    GameTreeTask,
    GameTreeTaskResult,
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
        tree_tasks = TreeExperiments._get_tree_tasks_if_not_exist(
            state_inputs,
            experiment_set,
            results_root_path,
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
                TreeExperiments._record_tree_test_result(
                    tree_name=result.tree_name,
                    result=result,
                    results_root_path=results_root_path,
                )

    @staticmethod
    def _get_game_tree_result(
        tree_task: GameTreeTask,
    ) -> GameTreeTaskResult:

        TaskPooler.log_message(
            f"Running {tree_task.tree_name} for {tree_task.state_name}..."
        )
        gs = deepcopy(tree_task.gs)
        TreeExperiments._add_ai_configs(gs, tree_task.tree_method)
        match tree_task.target:
            case "local":
                initiative = ActionSystem.get_initiative(gs)
                result = AiSystem.perform_action(gs, initiative)
                if result is None:
                    raise RuntimeError("AI can't perform action!")
                if result.policy_log is None:
                    raise RuntimeError("Expects a search policy log from AI.")
                TaskPooler.log_message(
                    f"Finished {tree_task.tree_name} for {tree_task.state_name}..."
                    f"\n"
                    f"tree took {result.action_runtime_seconds} seconds "
                    f"and {result.policy_log.tree_size} nodes"
                )
                return GameTreeTaskResult(
                    tree_name=tree_task.tree_name,
                    state_name=tree_task.state_name,
                    action=ActionMapper.map_action_to_model(result.action),
                    action_runtime_seconds=result.action_runtime_seconds,
                    tree_size_nodes=result.policy_log.tree_size,
                )
            case _:
                raise NotImplementedError()

    @staticmethod
    def _record_tree_test_result(
        tree_name: str,
        result: GameTreeTaskResult,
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
    def _get_tree_tasks_if_not_exist(
        state_inputs: dict[str, GameState],
        experiment_set: TreeExperimentSetConfig,
        results_root_path: Path,
    ) -> list[GameTreeTask]:
        """
        Gets a tree task for all state inputs and tree methods.
        Does not generate a task the tree results already exists.
        """
        return [
            GameTreeTask(
                tree_name=tree_name,
                state_name=state_name,
                gs=state,
                tree_method=tree_method,
                target=experiment_set.target,
            )
            for tree_name, tree_method in experiment_set.tree_methods.items()
            if not (results_root_path / f"{tree_name}.jsonl").exists()
            for state_name, state in state_inputs.items()
        ]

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
