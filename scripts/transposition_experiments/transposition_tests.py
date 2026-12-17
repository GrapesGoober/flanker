from itertools import product
from pathlib import Path
from time import sleep

import requests
from common.scene_utils import SceneUtils
from common.task_pooler import TaskPooler
from flanker_ai.search_states.common.ai_transposition_key_service import (
    AiTranspositionKeyService,
    CacheKey,
)
from flanker_core.gamestate import GameState
from transposition_experiments.models import (
    ApiTranspositionTestRequest,
    ApiTranspositionTestResponse,
    GroundTruthTreeResult,
    StateKey,
    TranspositionExperimentMetadata,
    TranspositionExperimentSetConfig,
    TranspositionTest,
    TranspositionTestKey,
    TranspositionTestResult,
)


class TranspositionTests:

    @staticmethod
    def get_metadatas(
        experiment_set: TranspositionExperimentSetConfig,
    ) -> list[TranspositionExperimentMetadata]:
        return [
            TranspositionExperimentMetadata(
                test_key=TranspositionTestKey(
                    key_methods_name=key_methods_name,
                    perturb_size=perturb_size,
                    map_name=map_name,
                ),
                key_methods=key_methods,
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
    def write_metadata(
        metadata: TranspositionExperimentMetadata,
        results_root_path: Path,
    ) -> None:
        results_root_path.mkdir(parents=True, exist_ok=True)
        file_path = results_root_path / f"{metadata.test_key}-metadata.json"
        with file_path.open("w") as metadata_file:
            metadata_file.write(metadata.model_dump_json(indent=2))

    @staticmethod
    def get_all_transposition_tests(
        experiment_set: TranspositionExperimentSetConfig,
        states: dict[StateKey, GameState],
        tree_results: dict[StateKey, GroundTruthTreeResult],
    ) -> list[TranspositionTest]:
        """
        Pairs up the base states and trees against their perturbed counterparts
        into a transposition test, for all transposition key methods. This assumes
        that the states and tree results all the `StateKey` permutations, otherwise
        will throw `KeyError`.
        """

        tests: list[TranspositionTest] = []
        for map_name, perturb_size, index in product(
            experiment_set.maps,
            experiment_set.state_perturb_sizes,
            range(experiment_set.target_n_tests),
        ):
            for (
                key_methods_name,
                key_methods,
            ) in experiment_set.transposition_key_methods.items():
                state_a_key = StateKey(
                    map_name=map_name,
                    state_type="base",
                    state_index=index,
                )
                state_b_key = StateKey(
                    map_name=map_name,
                    state_type=("perturb", perturb_size),
                    state_index=index,
                )
                tests.append(
                    TranspositionTest(
                        test_key=TranspositionTestKey(
                            key_methods_name=key_methods_name,
                            map_name=map_name,
                            perturb_size=perturb_size,
                        ),
                        key_methods=key_methods,
                        state_a=states[state_a_key],
                        state_b=states[state_b_key],
                        tree_a_payoff=tree_results[state_a_key].payoff_value,
                        tree_b_payoff=tree_results[state_b_key].payoff_value,
                        target=experiment_set.target,
                    )
                )

        return tests

    @staticmethod
    def run_transposition_test(
        transposition_test: TranspositionTest,
    ) -> tuple[TranspositionTestKey, TranspositionTestResult]:
        TaskPooler.log_message(
            f"Running transposition test {transposition_test.test_key}"
        )

        match transposition_test.target:
            case "local":
                key_a: CacheKey = AiTranspositionKeyService.get_key(
                    gs=transposition_test.state_a,
                    transposition_schemes=transposition_test.key_methods,
                )
                key_b: CacheKey = AiTranspositionKeyService.get_key(
                    gs=transposition_test.state_b,
                    transposition_schemes=transposition_test.key_methods,
                )
                key_is_same = key_a == key_b
                test_result = TranspositionTestResult(
                    key_is_same=key_is_same,
                    tree_a_payoff=transposition_test.tree_a_payoff,
                    tree_b_payoff=transposition_test.tree_b_payoff,
                )
            case target_url:
                test_request = ApiTranspositionTestRequest(
                    state_a=SceneUtils.serialize_state(transposition_test.state_a),
                    state_b=SceneUtils.serialize_state(transposition_test.state_b),
                    key_methods=transposition_test.key_methods,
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
                            f"Rerunning {transposition_test.test_key} "
                            f"in {delay_seconds} seconds",
                        )
                        sleep(delay_seconds)
                        delay_seconds *= 2
                api_result = ApiTranspositionTestResponse.model_validate_json(
                    response.text
                )
                test_result = TranspositionTestResult(
                    key_is_same=api_result.key_is_same,
                    tree_a_payoff=transposition_test.tree_a_payoff,
                    tree_b_payoff=transposition_test.tree_b_payoff,
                )

        TaskPooler.log_message(f"    {transposition_test.test_key} done, recording...")
        return transposition_test.test_key, test_result

    @staticmethod
    def record_transposition_test_result(
        test_key: TranspositionTestKey,
        result: TranspositionTestResult,
        results_root_path: Path,
    ) -> None:
        metadata = TranspositionTests._load_metadata_from_file(
            test_key,
            results_root_path,
        )
        if metadata.n_tests >= metadata.target_n_tests:
            return
        metadata.n_tests += 1
        TranspositionTests.write_metadata(metadata, results_root_path)

        result_path = results_root_path / f"{test_key}.jsonl"
        with result_path.open("a") as results_file:
            results_file.write(result.model_dump_json())
            results_file.write("\n")

    @staticmethod
    def _load_metadata_from_file(
        test_key: TranspositionTestKey,
        results_root_path: Path,
    ) -> TranspositionExperimentMetadata:
        file_path = results_root_path / f"{test_key}-metadata.json"
        if not file_path.is_file():
            raise FileNotFoundError(f"Metadata file for {test_key} does not exist")
        file_data = file_path.read_text()
        if not file_data:
            raise ValueError(f"{file_path} file is empty")
        return TranspositionExperimentMetadata.model_validate_json(file_data)
