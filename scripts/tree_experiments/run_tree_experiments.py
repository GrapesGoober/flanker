from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from typing import Any

from procedural_state_generator import (
    get_game_state,
    get_state_from_map,
)
from tree_experiment_models import (
    TreeExperiment,
    TreeExperimentSetConfig,
    TreeTest,
)

_log_file_path: str | None = None
_log_lock: LockType | None = None


def main() -> None:
    experiment_set = get_config(
        config_path="./scripts/configs/tree-experiment-config.json",
    )
    results_root_path = Path("./scripts/outputs/tree-experiment-results/")

    # Configs parallel-safe logs
    log_file_path = results_root_path / "run_transposition_experiment.log"
    log_lock: LockType = Lock()
    configure_logging(str(log_file_path), log_lock)

    experiments = get_experiments(experiment_set)
    tests = get_tests(experiments)
    [print(test.name) for test in tests]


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
            name="test-tree-experiment",
            target_n_tests=experiment_set.target_n_tests,
            map=experiment_set.map,
            ground_truth_method=experiment_set.ground_truth_method,
            testing_method=experiment_set.testing_method,
            target_url=experiment_set.target_url,
        )
    ]


def get_tests(
    experiments: list[TreeExperiment],
) -> list[TreeTest]:
    return [
        TreeTest(
            name="test-tree-experiment",
            gs=get_state_from_map(
                map=get_game_state(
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


if __name__ == "__main__":
    main()
