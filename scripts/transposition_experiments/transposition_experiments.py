import random
from copy import deepcopy
from itertools import product
from multiprocessing import Lock
from multiprocessing.pool import Pool, ThreadPool
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from time import sleep
from typing import Literal

import requests
from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from common.task_pooler import TaskPooler
from flanker_ai.ai_system import AiSystem
from flanker_ai.config_models import AiConfigComponent, SearchPolicyConfig
from flanker_ai.search_states.common.ai_transposition_key_service import (
    AiTranspositionKeyService,
    CacheKey,
)
from flanker_core.gamestate import GameState
from flanker_core.models import components
from flanker_core.systems.action_system import ActionSystem
from transposition_experiments.transposition_experiment_models import (
    ApiTranspositionTestRequest,
    ApiTranspositionTestResponse,
    ApiTreePayoffRequest,
    ApiTreePayoffResponse,
    InputStatePair,
    InputStatePairConfig,
    InputStatePairRecord,
    StatePopulatingMethod,
    TranspositionExperiment,
    TranspositionExperimentMetadata,
    TranspositionExperimentSetConfig,
    TranspositionTestResult,
    TranspositionTestRun,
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

        # Safety check if there are other data still there. Should be a clean run.
        TranspositionExperiments._raise_if_results_exists(results_root_path)

        # Local experiment-set gets true parallelism,
        # but cloud experiments gets multi-threadeds
        pool_method = "thread"
        if experiment_set.target == "local":
            pool_method = "process"

        # Get all the input sequences once, to reuse across experiments.
        with TaskPooler.get_pool(
            pool_method=pool_method,
            max_workers=experiment_set.max_workers,
            log_file_path=log_file_path,
            log_lock=log_lock,
        ) as pool:
            input_sequences_by_name = TranspositionExperiments._get_input_sequences(
                experiment_set=experiment_set,
                pool=pool,
            )
        TranspositionExperiments._save_sequences_to_file(
            input_sequences_by_name=input_sequences_by_name,
            results_root_path=results_root_path,
        )

        # Init each experiment permutations
        experiments = TranspositionExperiments._get_transposition_experiments(
            experiment_set=experiment_set,
            input_sequences_by_name=input_sequences_by_name,
        )
        TranspositionExperiments._init_experiment_metadata_files(
            experiments=experiments,
            results_root_path=results_root_path,
        )

        # Generate tests for all experiments.
        transposition_tests = TranspositionExperiments._get_all_transposition_tests(
            experiment_configs=experiments,
        )
        random.shuffle(transposition_tests)

        # Run all the tests.
        with TaskPooler.get_pool(
            pool_method=pool_method,
            max_workers=experiment_set.max_workers,
            log_file_path=log_file_path,
            log_lock=log_lock,
        ) as pool:
            results = pool.imap_unordered(
                TranspositionExperiments._run_transposition_test,
                transposition_tests,
            )
            for experiment_name, result in results:
                TranspositionExperiments._record_transposition_test_result(
                    experiment_name=experiment_name,
                    result=result,
                    results_root_path=results_root_path,
                )

    @staticmethod
    def _get_config(config_path: str) -> TranspositionExperimentSetConfig:
        with open(config_path, "r") as f:
            return TranspositionExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _save_sequences_to_file(
        input_sequences_by_name: dict[str, list[InputStatePair]],
        results_root_path: Path,
    ) -> None:
        for sequence_name, sequence in input_sequences_by_name.items():
            file_path = results_root_path / f"inputs-{sequence_name}.jsonl"
            file_path.parent.mkdir(parents=True, exist_ok=True)
            if file_path.is_file():
                return
            with file_path.open("w") as sequence_file:
                sequence_file.writelines(
                    InputStatePairRecord(
                        state_a=SceneUtils.serialize_state(input_states.state_a),
                        state_b=SceneUtils.serialize_state(input_states.state_b),
                        tree_a_payoff=input_states.tree_a_payoff,
                        tree_b_payoff=input_states.tree_b_payoff,
                    ).model_dump_json(indent=None)
                    + "\n"  # Mildly infuriating missing newline
                    for input_states in sequence
                )

    @staticmethod
    def _get_input_sequences(
        experiment_set: TranspositionExperimentSetConfig,
        pool: Pool | ThreadPool,
    ) -> dict[str, list[InputStatePair]]:
        map_states: dict[str, GameState] = {
            map_name: SceneUtils.get_game_state(
                scene_names=[map_name],
            )
            for map_name in experiment_set.maps
        }
        input_configs: list[InputStatePairConfig] = [
            InputStatePairConfig(
                name=f"{state_method_name}-{map_name}",
                map_state=map_states[map_name],
                state_method=state_method,
                ai_config=experiment_set.game_tree_method,
                target=experiment_set.target,
            )
            for (state_method_name, state_method), map_name in product(
                experiment_set.state_populating_methods.items(),
                experiment_set.maps,
            )
            for _ in range(experiment_set.target_n_tests)
        ]
        input_sequences_by_name: dict[str, list[InputStatePair]] = {}
        results = pool.imap_unordered(
            TranspositionExperiments._get_input_state_pair,
            input_configs,
        )
        for name, input_pair in results:
            input_sequences_by_name.setdefault(name, [])
            input_sequences_by_name[name].append(input_pair)
        return input_sequences_by_name

    @staticmethod
    def _get_input_state_pair(
        config: InputStatePairConfig,
    ) -> tuple[str, InputStatePair]:
        TaskPooler.log_message(f"Generating state for {config.name}")
        TranspositionExperiments._add_ai_configs(config.map_state, config.ai_config)
        state_a = StatePopulator.get_state_from_map(
            map=config.map_state,
            initiative="random",
        )

        match config.state_method:
            case StatePopulatingMethod.Random():
                initiative = ActionSystem.get_initiative(state_a)
                state_b = StatePopulator.get_state_from_map(
                    config.map_state,
                    initiative=initiative,
                )
            case StatePopulatingMethod.Perturbation():
                state_b = StatePopulator.get_perturbed_state(
                    state_a,
                    size=config.state_method.size,
                )

        tree_a_value: float = TranspositionExperiments._get_tree_payoff_value(
            gs=state_a,
            target=config.target,
        )
        tree_b_value: float = TranspositionExperiments._get_tree_payoff_value(
            gs=state_b,
            target=config.target,
        )

        TaskPooler.log_message(f"  Input pair {config.name} done...")

        return config.name, InputStatePair(
            state_a=state_a,
            state_b=state_b,
            tree_a_payoff=tree_a_value,
            tree_b_payoff=tree_b_value,
        )

    @staticmethod
    def _get_transposition_experiments(
        experiment_set: TranspositionExperimentSetConfig,
        input_sequences_by_name: dict[str, list[InputStatePair]],
    ) -> list[TranspositionExperiment]:
        """
        Returns all permutations of experiments given the experiment set config.
        """
        return [  # Oh jeez, this is so disgusting. I should clean this up.
            TranspositionExperiment(
                state_sequence=input_sequences_by_name[
                    f"{state_method_name}-{map_name}"
                ],
                key_methods=key_methods,
                target=experiment_set.target,
                metadata=TranspositionExperimentMetadata(
                    name=f"{key_methods_name}-{state_method_name}-{map_name}",
                    state_populating_method_name=state_method_name,
                    state_populating_method=state_method,
                    key_method_name=key_methods_name,
                    key_methods=key_methods,
                    map_name=map_name,
                    n_tests=0,
                    target_n_tests=experiment_set.target_n_tests,
                ),
            )
            for (
                (state_method_name, state_method),
                (key_methods_name, key_methods),
                map_name,
            ) in product(
                experiment_set.state_populating_methods.items(),
                experiment_set.transposition_key_methods.items(),
                experiment_set.maps,
            )
        ]

    @staticmethod
    def _raise_if_results_exists(
        results_root_path: Path,
    ) -> None:
        result_files = [
            file
            for pattern in ("*.jsonl", "*.json")
            for file in results_root_path.glob(pattern)
        ]
        if result_files:
            raise FileExistsError(
                f"Results folder not empty: {', '.join(file.stem for file in result_files)}"
            )
        results_root_path.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _init_experiment_metadata_files(
        experiments: list[TranspositionExperiment],
        results_root_path: Path,
    ) -> None:
        for experiment in experiments:
            file_path = results_root_path / f"{experiment.metadata.name}-metadata.json"
            file_path.parent.mkdir(parents=True, exist_ok=True)
            if file_path.is_file():
                return
            with file_path.open("w") as metadata_file:
                metadata_file.write(experiment.metadata.model_dump_json(indent=2))

    @staticmethod
    def _get_all_transposition_tests(
        experiment_configs: list[TranspositionExperiment],
    ) -> list[TranspositionTestRun]:
        return [
            TranspositionTestRun(
                experiment_name=experiment_config.metadata.name,
                state_a=input_state_pair.state_a,
                state_b=input_state_pair.state_b,
                tree_a_payoff=input_state_pair.tree_a_payoff,
                tree_b_payoff=input_state_pair.tree_b_payoff,
                key_methods=experiment_config.key_methods,
                target=experiment_config.target,
            )
            for experiment_config in experiment_configs
            for input_state_pair in experiment_config.state_sequence
        ]

    @staticmethod
    def _run_transposition_test(
        test_run_config: TranspositionTestRun,
    ) -> tuple[str, TranspositionTestResult]:
        TaskPooler.log_message(
            f"Running transposition test {test_run_config.experiment_name}"
        )

        match test_run_config.target:
            case "local":
                key_a: CacheKey = AiTranspositionKeyService.get_key(
                    gs=test_run_config.state_a,
                    transposition_schemes=test_run_config.key_methods,
                )
                key_b: CacheKey = AiTranspositionKeyService.get_key(
                    gs=test_run_config.state_b,
                    transposition_schemes=test_run_config.key_methods,
                )
                key_is_same = key_a == key_b
                test_result = TranspositionTestResult(
                    key_is_same=key_is_same,
                    tree_a_payoff=test_run_config.tree_a_payoff,
                    tree_b_payoff=test_run_config.tree_b_payoff,
                )
            case target_url:
                test_request = ApiTranspositionTestRequest(
                    state_a=SceneUtils.serialize_state(test_run_config.state_a),
                    state_b=SceneUtils.serialize_state(test_run_config.state_b),
                    key_methods=test_run_config.key_methods,
                )
                response: requests.Response | None = None
                delay_seconds = 30
                while True:  # Keep retrying requests if it fails
                    try:
                        response = requests.post(
                            f"{target_url}/api/rpc/experiment/get-transposition-test",
                            json=test_request.model_dump(),
                        )
                        response.raise_for_status()
                        break
                    except requests.RequestException as e:
                        TaskPooler.log_message(f"Request had error {e}")
                        TaskPooler.log_message(
                            f"Rerunning {test_run_config.experiment_name} "
                            f"in {delay_seconds} seconds",
                        )
                        sleep(delay_seconds)
                        delay_seconds *= 2
                api_result = ApiTranspositionTestResponse.model_validate_json(
                    response.text
                )
                test_result = TranspositionTestResult(
                    key_is_same=api_result.key_is_same,
                    tree_a_payoff=test_run_config.tree_a_payoff,
                    tree_b_payoff=test_run_config.tree_b_payoff,
                )

        TaskPooler.log_message(
            f"    {test_run_config.experiment_name} done, recording..."
        )
        return test_run_config.experiment_name, test_result

    @staticmethod
    def _get_tree_payoff_value(
        gs: GameState,
        target: Literal["local"] | str,
    ) -> float:
        match target:
            case "local":
                gs = deepcopy(gs)
                initiative = ActionSystem.get_initiative(gs)
                result = AiSystem.perform_action(gs, initiative)
                if result is None:
                    raise RuntimeError("AI can't perform action!")
                if result.policy_log is None:
                    raise RuntimeError("Expects a search policy log from AI.")
                TaskPooler.log_message(
                    f"tree took {result.action_runtime_seconds} seconds"
                )
                TaskPooler.log_message(f"\t and {result.policy_log.tree_size} nodes")
                return result.policy_log.action_value
            case _:
                request_model = ApiTreePayoffRequest(
                    state=SceneUtils.serialize_state(gs),
                )
                response: requests.Response | None = None
                delay_seconds = 30
                while True:  # Keep retrying requests if it fails
                    try:
                        response = requests.post(
                            f"{target}/api/rpc/experiment/get-tree-payoff",
                            json=request_model.model_dump(),
                        )
                        response.raise_for_status()
                        break
                    except requests.RequestException as e:
                        TaskPooler.log_message(f"Request had error {e}")
                        TaskPooler.log_message(
                            f"Rerunning get-tree-payoff in {delay_seconds} seconds"
                        )
                        sleep(delay_seconds)
                        delay_seconds *= 2
                api_result = ApiTreePayoffResponse.model_validate_json(response.text)
                return api_result.payoff_value

    @staticmethod
    def _add_ai_configs(
        gs: GameState,
        ai_config: SearchPolicyConfig,
    ) -> None:
        gs.add_entity(
            AiConfigComponent(
                faction=components.InitiativeState.Faction.BLUE,
                config=ai_config,
            ),
        )
        gs.add_entity(
            AiConfigComponent(
                faction=components.InitiativeState.Faction.RED,
                config=ai_config,
            ),
        )

    @staticmethod
    def _get_metadata(
        experiment_name: str,
        results_root_path: Path,
    ) -> TranspositionExperimentMetadata:
        file_path = results_root_path / f"{experiment_name}-metadata.json"
        if not file_path.is_file():
            raise FileNotFoundError(
                f"Metadata file for {experiment_name} does not exist"
            )

        file_data = file_path.read_text()
        if not file_data:
            raise ValueError(f"{file_path} file is empty")
        return TranspositionExperimentMetadata.model_validate_json(file_data)

    @staticmethod
    def _record_transposition_test_result(
        experiment_name: str,
        result: TranspositionTestResult,
        results_root_path: Path,
    ) -> None:
        metadata = TranspositionExperiments._get_metadata(
            experiment_name,
            results_root_path,
        )
        if metadata.n_tests >= metadata.target_n_tests:
            return
        metadata.n_tests += 1

        metadata_path = results_root_path / f"{experiment_name}-metadata.json"
        if not metadata_path.is_file():
            raise FileNotFoundError(
                f"Metadata file for {experiment_name} does not exist"
            )
        metadata_path.write_text(metadata.model_dump_json(indent=2))

        result_path = results_root_path / f"{experiment_name}.jsonl"
        with result_path.open("a") as results_file:
            results_file.write(result.model_dump_json())
            results_file.write("\n")
