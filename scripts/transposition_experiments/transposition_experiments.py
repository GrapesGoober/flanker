from multiprocessing import Lock
from multiprocessing.pool import Pool, ThreadPool
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from random import seed

from common.task_pooler import TaskPooler
from transposition_experiments.ground_truth_trees import GroundTruthTrees
from transposition_experiments.models import (
    TranspositionExperimentSetConfig,
)
from transposition_experiments.state_inputs import StateInputs
from transposition_experiments.transposition_tests import TranspositionTests


class TranspositionExperiments:
    @staticmethod
    def run_transposition_experiments() -> None:
        seed(0)  # Keep a seed so all experiments are consistent

        experiment_set = TranspositionExperiments._get_config(
            config_path="./scripts/configs/transposition-experiment-config.json",
        )
        results_root_path = Path("./scripts/outputs/transposition-experiment-results/")
        tree_results_file = results_root_path / "tree-results.jsonl"
        states_root_path = results_root_path / "states"
        test_results_folder = results_root_path / "test-results"

        # Refuse to run tests over existing results because there is a complex
        # relationship between state pairings. Ideally I should implement
        # the test results to be batchable, so it should only run and save only
        # as needed. That's a future task for now.
        if test_results_folder.exists():
            raise FileExistsError(f"{test_results_folder} already exists")

        # Configs parallel-safe logs
        log_file_path = results_root_path / "run_transposition_experiment.log"
        log_lock: LockType = Lock()
        TaskPooler.configure_logging(str(log_file_path), log_lock)

        # Local gets true parallelism, cloud experiments get threaded
        pool_method = "thread"
        if experiment_set.target == "local":
            pool_method = "process"

        # Run the game-trees and tests in a pool, separately and saved to file
        with TaskPooler.get_pool(
            pool_method=pool_method,
            max_workers=experiment_set.max_workers,
            log_file_path=log_file_path,
            log_lock=log_lock,
        ) as pool:
            TranspositionExperiments._run_trees(
                experiment_set=experiment_set,
                tree_results_file=tree_results_file,
                states_root_path=states_root_path,
                pool=pool,
            )

            TranspositionExperiments._run_transposition_tests(
                experiment_set=experiment_set,
                test_results_folder=test_results_folder,
                tree_results_file=tree_results_file,
                states_root_path=states_root_path,
                pool=pool,
            )

    @staticmethod
    def _get_config(
        config_path: str,
    ) -> TranspositionExperimentSetConfig:
        with open(config_path, "r") as f:
            return TranspositionExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _run_trees(
        experiment_set: TranspositionExperimentSetConfig,
        tree_results_file: Path,
        states_root_path: Path,
        pool: Pool | ThreadPool,
    ) -> None:

        # Get all the states to run the tree payoffs
        TaskPooler.log_message("Generating states if needed...")
        state_inputs = StateInputs.load_or_generate_states(
            experiment_set=experiment_set,
            states_root_path=states_root_path,
        )

        # Run all trees in parallel, ahead of the transposition key tests
        TaskPooler.log_message("Running trees if needed...")
        tree_tasks = GroundTruthTrees.get_needed_tree_tasks(
            experiment_set=experiment_set,
            states=state_inputs,
            tree_results_file=tree_results_file,
        )
        test_results = pool.imap_unordered(
            GroundTruthTrees.run_tree_task,
            tree_tasks,
        )
        for test_result in test_results:
            with tree_results_file.open("a") as results_file:
                results_file.write(test_result.model_dump_json())
                results_file.write("\n")

    @staticmethod
    def _run_transposition_tests(
        experiment_set: TranspositionExperimentSetConfig,
        test_results_folder: Path,
        tree_results_file: Path,
        states_root_path: Path,
        pool: Pool | ThreadPool,
    ) -> None:

        TaskPooler.log_message("Running transposition tests...")

        metadatas = TranspositionTests.get_metadatas(experiment_set)
        for metadata in metadatas:
            TranspositionTests.write_metadata(metadata, test_results_folder)
        tree_results = GroundTruthTrees.get_tree_results(tree_results_file)
        state_inputs = StateInputs.load_or_generate_states(
            experiment_set=experiment_set,
            states_root_path=states_root_path,
        )
        transposition_tests = TranspositionTests.get_all_transposition_tests(
            experiment_set=experiment_set,
            states=state_inputs,
            tree_results=tree_results,
        )
        test_results = pool.imap_unordered(
            TranspositionTests.run_transposition_test,
            transposition_tests,
        )
        for test_key, test_result in test_results:
            TranspositionTests.record_transposition_test_result(
                test_key=test_key,
                result=test_result,
                results_root_path=test_results_folder,
            )
