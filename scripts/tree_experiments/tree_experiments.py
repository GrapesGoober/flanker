from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from random import seed
from typing import Iterable, Literal

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from common.task_pooler import TaskPooler
from common.tree_runner import TreeRunner
from flanker_ai.config_models import SearchPolicyConfig
from flanker_core.gamestate import GameState
from tree_experiments.tree_experiment_models import (
    GameTreeResult,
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

        TaskPooler.log_message("Loading states...")
        state_inputs_path = results_root_path / "states"
        map_gs = SceneUtils.get_game_state(scene_names=[experiment_set.map])
        state_inputs = TreeExperiments._load_or_generate_random_states(
            map_gs=map_gs,
            states_path=state_inputs_path / experiment_set.map,
            n_states=experiment_set.target_n_tests,
        )
        TaskPooler.log_message("States loaded, running trees...")

        tree_tasks = TreeExperiments.get_tree_tasks_if_not_exist(
            state_inputs,
            experiment_set.tree_methods,
            results_root_path,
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
                result_path = results_root_path / f"{result.tree_name}.jsonl"
                with result_path.open("a") as results_file:
                    results_file.write(result.model_dump_json())
                    results_file.write("\n")

        TaskPooler.log_message("Trees Done!")

    @staticmethod
    def _load_or_generate_random_states(
        map_gs: GameState,
        states_path: Path,
        n_states: int,
    ) -> dict[str, GameState]:
        """
        Loads state from file if exists; otherwise populate a
        new random one from the given map game state.
        """
        states_path.mkdir(parents=True, exist_ok=True)

        state_inputs: dict[str, GameState] = {}
        for i in range(n_states):
            state_name = f"state-{i}"
            state_file = states_path / f"{state_name}.json"

            if state_file.exists():
                gs = SceneUtils.deserialize_state(state_file.read_text())
            else:
                gs = StatePopulator.populate_state_from_map(map_gs)
                state_file.write_text(SceneUtils.serialize_state(gs))

            state_inputs[state_name] = gs

        return state_inputs

    @staticmethod
    def get_tree_tasks_if_not_exist(
        state_inputs_by_name: dict[str, GameState],
        tree_methods_by_tree_name: dict[str, SearchPolicyConfig],
        tree_results_root_path: Path,
        target: str | Literal["local"],
    ) -> list[GameTreeRun]:
        """
        Get tree tasks for all state inputs and tree methods.
        Does not generate a task if the exact tree result already exists.
        """
        existing_tasks: set[tuple[str, str]] = {
            (result.tree_name, result.state_name)
            for tree_name in tree_methods_by_tree_name
            for result in TreeExperiments._load_tree_results(
                tree_results_root_path / f"{tree_name}.jsonl"
            )
        }
        return [
            GameTreeRun(
                tree_name=tree_name,
                state_name=state_name,
                gs=TreeRunner.add_ai_configs(state, tree_method),
                target=target,
            )
            for tree_name, tree_method in tree_methods_by_tree_name.items()
            for state_name, state in state_inputs_by_name.items()
            if (tree_name, state_name) not in existing_tasks
        ]

    @staticmethod
    def _get_game_tree_result(
        tree_run: GameTreeRun,
    ) -> GameTreeResult:
        TaskPooler.log_message(
            f"Running {tree_run.tree_name} " f"for {tree_run.state_name}..."
        )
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
                        f"Rerunning {tree_run.tree_name}, {tree_run.state_name}"
                        f"in {delay_seconds} seconds..."
                    )

                result = TreeRunner.run_tree_task_api_call(
                    gs=tree_run.gs,
                    target_url=tree_run.target,
                    on_error_callback=_log_error,
                )

        TaskPooler.log_message(
            f"Finished {tree_run.tree_name} for {tree_run.state_name}...",
        )
        return GameTreeResult(
            tree_name=tree_run.tree_name,
            state_name=tree_run.state_name,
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
