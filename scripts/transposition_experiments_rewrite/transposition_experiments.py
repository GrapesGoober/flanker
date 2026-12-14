from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from typing import Callable

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from common.task_pooler import TaskPooler
from flanker_core.gamestate import GameState
from transposition_experiments_rewrite.transposition_experiment_models import (
    GroundTruthTreeTask,
    TranspositionExperimentSetConfig,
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

        # Get all the states to run the tree payoffs
        states_root_path = results_root_path / "states"
        state_inputs = TranspositionExperiments._get_state_inputs(
            experiment_set=experiment_set, states_root_path=states_root_path
        )
        [print(input_key) for input_key in state_inputs.keys()]
        [
            print(pair)
            for pair in TranspositionExperiments._get_input_pairs(
                experiment_set,
            )
        ]

        tree_tasks = TranspositionExperiments._get_all_tree_tasks(
            experiment_set=experiment_set,
            states=state_inputs,
        )

        [print(tree_task) for tree_task in tree_tasks]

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
    ) -> dict[str, GameState]:
        """
        Return all state permutations of all maps, base states, and perturb sizes.
        The states are resued from `states_root_path` if exists, otherwise re-generated.
        """

        states_root_path.mkdir(parents=True, exist_ok=True)
        states: dict[str, GameState] = {}
        for map_name in experiment_set.maps:
            map_gs = SceneUtils.get_game_state(scene_names=[map_name])
            for i in range(experiment_set.target_n_tests):

                # For each map, generate n base states
                base_name = f"{map_name}-base-state-{i}"
                base_state = TranspositionExperiments._load_or_generate_state(
                    state_file=states_root_path / f"{base_name}.json",
                    state_generator=lambda: (
                        StatePopulator.populate_state_from_map(map_gs)
                    ),
                )
                states[base_name] = base_state

                # For each base states, generate their corresponding perturbed states
                for perturb_size in experiment_set.state_perturb_sizes:
                    perturbed_name = f"{map_name}-perturb-{perturb_size}-state-{i}"
                    state = TranspositionExperiments._load_or_generate_state(
                        state_file=(states_root_path / f"{perturbed_name}.json"),
                        state_generator=lambda: (
                            StatePopulator.get_perturbed_state(
                                base_state,
                                size=perturb_size,
                            )
                        ),
                    )
                    states[perturbed_name] = state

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
    def _get_input_pairs(
        experiment_set: TranspositionExperimentSetConfig,
    ) -> list[tuple[str, str]]:
        """
        Placeholder method for pairing inputs together. Just a POC.
        """

        input_pairs: list[tuple[str, str]] = []

        for map_name in experiment_set.maps:
            for i in range(experiment_set.target_n_tests):
                base_name = f"{map_name}-base-state-{i}"
                for perturb_size in experiment_set.state_perturb_sizes:
                    perturbed_name = f"{map_name}-perturb-{perturb_size}-state-{i}"
                    input_pairs.append((base_name, perturbed_name))

        return input_pairs

    @staticmethod
    def _get_all_tree_tasks(
        experiment_set: TranspositionExperimentSetConfig,
        states: dict[str, GameState],
    ) -> list[GroundTruthTreeTask]:
        """
        Returns all tree tasks.
        """
        tree_tasks: list[GroundTruthTreeTask] = []
        for state_key, state in states.items():
            tree_tasks.append(
                GroundTruthTreeTask(
                    state_key=state_key,
                    game_tree_method=experiment_set.game_tree_method,
                    state=state,
                    target=experiment_set.target,
                )
            )
        return tree_tasks
