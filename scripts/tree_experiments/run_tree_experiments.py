from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from typing import Any

from tree_experiments.tree_experiment_models import (
    TreeExperiment,
    TreeExperimentSetConfig,
    TreeTest,
)

_log_file_path: str | None = None
_log_lock: LockType | None = None


def main():
    experiment_set = get_config(
        config_path="./scripts/configs/tree-experiment-config.json",
    )
    results_root_path = Path("./scripts/outputs/tree-experiment-results/")

    # Configs parallel-safe logs
    log_file_path = results_root_path / "run_transposition_experiment.log"
    log_lock: LockType = Lock()
    configure_logging(str(log_file_path), log_lock)

    experiments = get_experiments(experiment_set)
    test = get_tests(experiments)


def get_config(config_path: str) -> TreeExperimentSetConfig:
    with open(config_path, "r") as f:
        return TreeExperimentSetConfig.model_validate_json(f.read())


def configure_logging(log_file_path: str, log_lock: Any) -> None:
    global _log_file_path, _log_lock
    _log_file_path = log_file_path
    _log_lock = log_lock


def get_experiments(
    experiment_set: TreeExperimentSetConfig,
) -> list[TreeExperiment]: ...


def get_tests(
    experiments: list[TreeExperiment],
) -> list[TreeTest]: ...


if __name__ == "__main__":
    main()
