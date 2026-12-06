from copy import deepcopy
from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from typing import Literal

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from common.task_pooler import TaskPooler
from flanker_ai.ai_system import AiSystem
from flanker_ai.config_models import AiConfigComponent, SearchPolicyConfig
from flanker_core.gamestate import GameState
from flanker_core.models.components import InitiativeState
from flanker_core.systems.action_system import ActionSystem
from tree_experiments.tree_experiment_models import (
    TreeExperiment,
    TreeExperimentSetConfig,
    TreeResult,
    TreeTest,
    TreeTestResult,
)


class TreeExperiments:
    @staticmethod
    def run_tree_experiments() -> None:
        experiment_set = TreeExperiments._get_config(
            config_path="./scripts/configs/tree-experiment-config.json",
        )
        results_root_path = Path("./scripts/outputs/tree-experiment-results/")

        # Configs parallel-safe logs
        log_file_path = results_root_path / "run_transposition_experiment.log"
        log_lock: LockType = Lock()
        TaskPooler.configure_logging(str(log_file_path), log_lock)

        tree_experiments = TreeExperiments._get_experiments(experiment_set)
        tree_tests = TreeExperiments._get_tests(tree_experiments)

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
                TreeExperiments._test_tree,
                tree_tests,
            )
            for result in results:
                TreeExperiments._record_tree_test_result(
                    experiment_name=result.experiment_name,
                    result=result,
                    results_root_path=results_root_path,
                )

    @staticmethod
    def _test_tree(
        tree_test: TreeTest,
    ) -> TreeTestResult:

        return TreeTestResult(
            experiment_name=tree_test.experiment_name,
            ground_truth_result=TreeExperiments._get_tree_result(
                gs=tree_test.gs,
                ai_config=tree_test.ground_truth_method,
                target="local",
            ),
            testing_method_result=TreeExperiments._get_tree_result(
                gs=tree_test.gs,
                ai_config=tree_test.testing_method,
                target="local",
            ),
        )

    @staticmethod
    def _record_tree_test_result(
        experiment_name: str,
        result: TreeTestResult,
        results_root_path: Path,
    ) -> None:
        result_path = results_root_path / f"{experiment_name}.jsonl"
        with result_path.open("a") as results_file:
            results_file.write(result.model_dump_json())
            results_file.write("\n")

    @staticmethod
    def _get_config(config_path: str) -> TreeExperimentSetConfig:
        with open(config_path, "r") as f:
            return TreeExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _get_experiments(
        experiment_set: TreeExperimentSetConfig,
    ) -> list[TreeExperiment]:
        # TODO: add permutation
        return [
            TreeExperiment(
                experiment_name="test-tree-experiment",
                target_n_tests=experiment_set.target_n_tests,
                map=experiment_set.map,
                ground_truth_method=experiment_set.ground_truth_method,
                testing_method=experiment_set.testing_method,
                target_url=experiment_set.target,
            )
        ]

    @staticmethod
    def _get_tests(
        experiments: list[TreeExperiment],
    ) -> list[TreeTest]:
        return [
            TreeTest(
                experiment_name="test-tree-experiment",
                gs=StatePopulator.get_state_from_map(
                    map=SceneUtils.get_game_state(
                        scene_names=[experiment.map],
                    ),
                    initiative="random",
                ),
                ground_truth_method=experiment.ground_truth_method,
                testing_method=experiment.testing_method,
            )
            for experiment in experiments
            for _ in range(experiment.target_n_tests)
        ]

    @staticmethod
    def _get_tree_result(
        gs: GameState,
        ai_config: SearchPolicyConfig,
        target: Literal["local"] | str,
    ) -> TreeResult:
        gs = deepcopy(gs)
        TreeExperiments._add_ai_configs(gs, ai_config)

        match target:
            case "local":
                initiative = ActionSystem.get_initiative(gs)
                result = AiSystem.perform_action(gs, initiative)
                if result is None:
                    raise RuntimeError("AI can't perform action!")
                if result.policy_log is None:
                    raise RuntimeError("Expects a search policy log from AI.")
                TaskPooler.log_message(
                    f"tree took {result.action_runtime_seconds} seconds "
                    f"and {result.policy_log.tree_size} nodes"
                )
                return TreeResult(
                    action=result.action,
                    action_runtime_seconds=result.action_runtime_seconds,
                    tree_size_nodes=result.policy_log.tree_size,
                )
            case _:
                raise NotImplementedError()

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
