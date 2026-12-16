from itertools import product
from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from typing import Callable

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from common.task_pooler import TaskPooler
from common.tree_runner import TreeRunner
from flanker_core.gamestate import GameState
from transposition_experiments_rewrite.transposition_experiment_models import (
    GroundTruthTreeResult,
    GroundTruthTreeTask,
    StateKey,
    StatePair,
    TranspositionExperimentMetadata,
    TranspositionExperimentSetConfig,
    TranspositionTest,
    TranspositionTestKey,
)


class TranspositionExperiments:
    @staticmethod
    def run_transposition_experiments() -> None:
        experiment_set = TranspositionExperiments._get_config(
            config_path="./scripts/configs/transposition-experiment-config.json",
        )
        results_root_path = Path("./scripts/outputs/transposition-experiment-results/")

        # Configs parallel-safe logs
        log_file_path = results_root_path / "run_transposition_experiment.log"
        log_lock: LockType = Lock()
        TaskPooler.configure_logging(str(log_file_path), log_lock)

        # Local gets true parallelism, cloud experiments get threaded
        pool_method = "thread"
        if experiment_set.target == "local":
            pool_method = "process"

        # Get all the states to run the tree payoffs
        states_root_path = results_root_path / "states"
        state_inputs = TranspositionExperiments._get_state_inputs(
            experiment_set=experiment_set, states_root_path=states_root_path
        )

        # Run all trees in parallel, ahead of the transposition key tests
        tree_results_file = results_root_path / "tree-results.jsonl"
        tree_tasks = TranspositionExperiments._get_needed_tree_tasks(
            experiment_set=experiment_set,
            states=state_inputs,
            tree_results_file=tree_results_file,
        )
        with TaskPooler.get_pool(
            pool_method=pool_method,
            max_workers=experiment_set.max_workers,
            log_file_path=log_file_path,
            log_lock=log_lock,
        ) as pool:
            results = pool.imap_unordered(
                TranspositionExperiments._run_tree_task,
                tree_tasks,
            )
            for result in results:
                with tree_results_file.open("a") as results_file:
                    results_file.write(result.model_dump_json())
                    results_file.write("\n")

        # Run all the transposition tree tests
        state_pairs = TranspositionExperiments._get_state_pairs(
            experiment_set=experiment_set,
            states=state_inputs,
            tree_results_file=tree_results_file,
        )
        metadatas = TranspositionExperiments._get_metadatas(experiment_set)
        TranspositionExperiments._init_metadata_files(metadatas, results_root_path)
        transposition_tests = TranspositionExperiments._get_all_transposition_tests(
            experiment_set=experiment_set,
            state_pairs=state_pairs,
        )

        [print(test.test_key) for test in transposition_tests]

    @staticmethod
    def _get_config(
        config_path: str,
    ) -> TranspositionExperimentSetConfig:
        with open(config_path, "r") as f:
            return TranspositionExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _get_state_inputs(
        experiment_set: TranspositionExperimentSetConfig,
        states_root_path: Path,
    ) -> dict[StateKey, GameState]:
        """
        Return all state permutations of all maps, base states, and perturb sizes.
        The states are resued from `states_root_path` if exists, otherwise re-generated.
        """

        states_root_path.mkdir(parents=True, exist_ok=True)

        # Generate states identified by a string name.
        # This identifier would be used throughout the experiments.
        states: dict[StateKey, GameState] = {}

        for map_name in experiment_set.maps:
            map_gs = SceneUtils.get_game_state(scene_names=[map_name])
            for i in range(experiment_set.target_n_tests):

                # For each map, generate n base states
                base_state_key = StateKey(
                    map_name=map_name,
                    state_type="base",
                    state_index=i,
                )
                base_state = TranspositionExperiments._load_or_generate_state(
                    state_file=states_root_path / f"{base_state_key}.json",
                    state_generator=lambda: (
                        StatePopulator.populate_state_from_map(map_gs)
                    ),
                )
                states[base_state_key] = base_state

                # For each base states, generate their corresponding perturbed states
                for perturb_size in experiment_set.state_perturb_sizes:
                    perturbed_state_key = StateKey(
                        map_name=map_name,
                        state_type=("perturb", perturb_size),
                        state_index=i,
                    )
                    state = TranspositionExperiments._load_or_generate_state(
                        state_file=(states_root_path / f"{perturbed_state_key}.json"),
                        state_generator=lambda: (
                            StatePopulator.get_perturbed_state(
                                base_state,
                                size=perturb_size,
                            )
                        ),
                    )
                    states[perturbed_state_key] = state

        return states

    @staticmethod
    def _load_or_generate_state(
        state_file: Path,
        state_generator: Callable[[], GameState],
    ) -> GameState:
        """
        Load a state from file if exists; otherwise generates
        a new state, save it to file, and return.
        """
        if state_file.exists():
            gs = SceneUtils.deserialize_state(state_file.read_text())
        else:
            gs = state_generator()
            state_file.write_text(SceneUtils.serialize_state(gs, indent=2))

        return gs

    @staticmethod
    def _get_state_pairs(
        experiment_set: TranspositionExperimentSetConfig,
        states: dict[StateKey, GameState],
        tree_results_file: Path,
    ) -> list[StatePair]:
        """
        Get state pairs from state files and tree result file.
        """

        # Grab existing tree results.
        tree_results = TranspositionExperiments._get_tree_results(
            tree_results_file,
        )

        # Loop each map and perturb. Pair a base state to all its
        # corresponding perturb state.
        state_pairs: list[StatePair] = []
        for map_name in experiment_set.maps:
            for i in range(experiment_set.target_n_tests):
                state_a_key = StateKey(
                    map_name=map_name,
                    state_type="base",
                    state_index=i,
                )
                for perturb_size in experiment_set.state_perturb_sizes:
                    state_b_key = StateKey(
                        map_name=map_name,
                        state_type=("perturb", perturb_size),
                        state_index=i,
                    )
                    state_pairs.append(
                        StatePair(
                            map_name=map_name,
                            perturb_size=perturb_size,
                            state_a=states[state_a_key],
                            state_b=states[state_b_key],
                            tree_a_payoff=tree_results[state_a_key].payoff_value,
                            tree_b_payoff=tree_results[state_b_key].payoff_value,
                        )
                    )

        return state_pairs

    @staticmethod
    def _get_metadatas(
        experiment_set: TranspositionExperimentSetConfig,
    ) -> list[TranspositionExperimentMetadata]:
        """
        Returns metadatas.
        """
        return [
            TranspositionExperimentMetadata(
                test_key=TranspositionTestKey(
                    key_methods_name=key_methods_name,
                    perturb_size=perturb_size,
                    map_name=map_name,
                ),
                state_perturb_size=perturb_size,
                key_method_name=key_methods_name,
                key_methods=key_methods,
                map_name=map_name,
                n_tests=0,
                target_n_tests=experiment_set.target_n_tests,
            )
            for (
                perturb_size,
                (key_methods_name, key_methods),
                map_name,
            ) in product(
                experiment_set.state_perturb_sizes,
                experiment_set.transposition_key_methods.items(),
                experiment_set.maps,
            )
        ]

    @staticmethod
    def _get_all_transposition_tests(
        experiment_set: TranspositionExperimentSetConfig,
        state_pairs: list[StatePair],
    ) -> list[TranspositionTest]:
        """
        For each state pair, generate a set of transposition comparison tests
        for all key methods.
        """

        return [
            TranspositionTest(
                test_key=TranspositionTestKey(
                    key_methods_name=key_methods_name,
                    perturb_size=state_pair.perturb_size,
                    map_name=state_pair.map_name,
                ),
                state_a=state_pair.state_a,
                state_b=state_pair.state_b,
                tree_a_payoff=state_pair.tree_a_payoff,
                tree_b_payoff=state_pair.tree_b_payoff,
                key_methods=key_methods,
                target=experiment_set.target,
            )
            for (
                state_pair,
                (key_methods_name, key_methods),
            ) in product(
                state_pairs,
                experiment_set.transposition_key_methods.items(),
            )
        ]

    @staticmethod
    def _init_metadata_files(
        metadatas: list[TranspositionExperimentMetadata],
        results_root_path: Path,
    ) -> None:
        results_root_path.mkdir(parents=True, exist_ok=True)
        for metadata in metadatas:
            file_path = results_root_path / f"{metadata.test_key}-metadata.json"
            if file_path.is_file():
                return
            with file_path.open("w") as metadata_file:
                metadata_file.write(metadata.model_dump_json(indent=2))

    @staticmethod
    def _get_needed_tree_tasks(
        experiment_set: TranspositionExperimentSetConfig,
        states: dict[StateKey, GameState],
        tree_results_file: Path,
    ) -> list[GroundTruthTreeTask]:
        """
        Returns tree tasks that do not yet have any results.
        """

        # Grab existing tree results.
        tree_results = TranspositionExperiments._get_tree_results(
            tree_results_file,
        )

        # Create a new tree task for any state key without tree result.
        tree_tasks: list[GroundTruthTreeTask] = []
        for state_key, state in states.items():
            if state_key in tree_results.keys():
                continue
            tree_tasks.append(
                GroundTruthTreeTask(
                    state_key=state_key,
                    state=TreeRunner.add_ai_configs(
                        state, experiment_set.game_tree_method
                    ),
                    target=experiment_set.target,
                )
            )
        return tree_tasks

    @staticmethod
    def _run_tree_task(
        tree_task: GroundTruthTreeTask,
    ) -> GroundTruthTreeResult:
        TaskPooler.log_message(f"Running tree {tree_task.state_key}...")
        match tree_task.target:
            case "local":
                result = TreeRunner.run_tree_task(
                    gs=tree_task.state,
                )
            case _:

                def _log_error(
                    e: Exception,
                    delay_seconds: int,
                ) -> None:
                    TaskPooler.log_message(
                        f"Tree task request {tree_task.state_key} had error {e}"
                    )
                    TaskPooler.log_message(
                        f"Rerunning {tree_task.state_key} in {delay_seconds} seconds..."
                    )

                result = TreeRunner.run_tree_task_api_call(
                    gs=tree_task.state,
                    target_url=tree_task.target,
                    on_error_callback=_log_error,
                )
        TaskPooler.log_message(f"Tree {tree_task.state_key} done!")
        return GroundTruthTreeResult(
            state_key=tree_task.state_key,
            payoff_value=result.payoff_value,
        )

    @staticmethod
    def _get_tree_results(
        tree_results_file: Path,
    ) -> dict[StateKey, GroundTruthTreeResult]:
        """
        Returns tree results keyed by their state key, if file exists.
        """
        tree_results: dict[StateKey, GroundTruthTreeResult] = {}

        if not tree_results_file.exists():
            return tree_results

        with tree_results_file.open("r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    tree_result = GroundTruthTreeResult.model_validate_json(line)
                    tree_results[tree_result.state_key] = tree_result
        return tree_results
