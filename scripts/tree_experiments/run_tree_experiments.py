from copy import deepcopy
from datetime import datetime
from multiprocessing import Lock
from multiprocessing.pool import Pool, ThreadPool
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from typing import Any, Literal

from common.scene_utils import SceneUtils
from flanker_ai.ai_system import AiSystem
from flanker_ai.config_models import AiConfigComponent, SearchPolicyConfig
from flanker_core.gamestate import GameState
from flanker_core.models.actions import Action
from flanker_core.models.components import InitiativeState
from flanker_core.systems.action_system import ActionSystem
from tree_experiments.procedural_state_generator import (
    get_state_from_map,
)
from tree_experiments.tree_experiment_models import (
    TreeExperiment,
    TreeExperimentSetConfig,
    TreeTest,
    TreeTestResult,
)

_log_file_path: str | None = None
_log_lock: LockType | None = None


def run_tree_experiments() -> None:
    experiment_set = get_config(
        config_path="./scripts/configs/tree-experiment-config.json",
    )
    results_root_path = Path("./scripts/outputs/tree-experiment-results/")

    # Configs parallel-safe logs
    log_file_path = results_root_path / "run_transposition_experiment.log"
    log_lock: LockType = Lock()
    configure_logging(str(log_file_path), log_lock)

    tree_experiments = get_experiments(experiment_set)
    tree_tests = get_tests(tree_experiments)

    # Run all the tests.
    with get_pool(
        experiment_set=experiment_set,
        log_file_path=log_file_path,
        log_lock=log_lock,
    ) as pool:
        results = pool.imap_unordered(
            test_tree,
            tree_tests,
        )
        for result in results:
            record_tree_test_result(
                experiment_name=result.experiment_name,
                result=result,
                results_root_path=results_root_path,
            )


def test_tree(
    tree_test: TreeTest,
) -> TreeTestResult:

    return TreeTestResult(
        experiment_name=tree_test.experiment_name,
        ground_truth_optimal_action=get_tree_optimal_action(
            gs=tree_test.gs,
            ai_config=tree_test.ground_truth_method,
            target="local",
        ),
        testing_method_optimal_action=get_tree_optimal_action(
            gs=tree_test.gs,
            ai_config=tree_test.testing_method,
            target="local",
        ),
    )


def record_tree_test_result(
    experiment_name: str,
    result: TreeTestResult,
    results_root_path: Path,
) -> None:
    result_path = results_root_path / f"{experiment_name}.jsonl"
    with result_path.open("a") as results_file:
        results_file.write(result.model_dump_json())
        results_file.write("\n")


def get_config(config_path: str) -> TreeExperimentSetConfig:
    with open(config_path, "r") as f:
        return TreeExperimentSetConfig.model_validate_json(f.read())


def configure_logging(log_file_path: str, log_lock: Any) -> None:
    global _log_file_path, _log_lock
    _log_file_path = log_file_path
    _log_lock = log_lock


def get_experiments(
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


def get_tests(
    experiments: list[TreeExperiment],
) -> list[TreeTest]:
    return [
        TreeTest(
            experiment_name="test-tree-experiment",
            gs=get_state_from_map(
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


def get_pool(
    experiment_set: TreeExperimentSetConfig,
    log_file_path: Path,
    log_lock: LockType,
) -> Pool | ThreadPool:

    # Supports local running or if parallelize in cloud use threads for IO.
    pool_type: type[Pool] | type[ThreadPool]
    match experiment_set.target:
        case "local":
            pool_type = Pool
        case _:
            pool_type = ThreadPool

    return pool_type(
        processes=experiment_set.max_workers,
        initializer=configure_logging,
        initargs=(str(log_file_path), log_lock),
    )


def get_tree_optimal_action(
    gs: GameState,
    ai_config: SearchPolicyConfig,
    target: Literal["local"] | str,
) -> Action:
    gs = deepcopy(gs)
    add_ai_configs(gs, ai_config)

    match target:
        case "local":
            initiative = ActionSystem.get_initiative(gs)
            result = AiSystem.perform_action(gs, initiative)
            if result is None:
                raise RuntimeError("AI can't perform action!")
            if result.policy_log is None:
                raise RuntimeError("Expects a search policy log from AI.")
            log_message(f"tree took {result.action_runtime_seconds} seconds")
            log_message(f"\t and {result.policy_log.tree_size} nodes")
            return result.action
        case _:
            raise NotImplementedError()


def add_ai_configs(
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


def log_message(message: str) -> None:
    print(message)
    if _log_file_path is None or _log_lock is None:
        raise RuntimeError("Experiment file logging has not been configured")

    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    with _log_lock:
        with open(_log_file_path, "a") as log_file:
            log_file.write(f"{timestamp}\t{message}\n")
