from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from common.task_pooler import TaskPooler
from flanker_core.gamestate import GameState
from transposition_experiments_rewrite.transposition_experiment_models import (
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

        # Get all the inputs for testing: states and tree payoffs
        states_root_path = results_root_path / "states"
        state_inputs = TranspositionExperiments._get_state_inputs(
            experiment_set=experiment_set, states_root_path=states_root_path
        )
        [print(input_key) for input_key in state_inputs.keys()]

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

        states_root_path.mkdir(parents=True, exist_ok=True)

        states: dict[str, GameState] = {}

        for map_name in experiment_set.maps:
            map_gs = SceneUtils.get_game_state(scene_names=[map_name])
            for i in range(experiment_set.target_n_tests):

                # For each map, generate n base states
                base_name = f"{map_name}-base-state-{i}"
                base_state = TranspositionExperiments._load_or_generate_random_state(
                    base_map_gs=map_gs,
                    state_file=states_root_path / f"{base_name}.json",
                )
                states[base_name] = base_state

                # For each base states, generate their corresponding perturbed states
                for perturb_size in experiment_set.state_perturb_sizes:
                    perturbed_name = f"{map_name}-perturb-{perturb_size}-state-{i}"
                    state = TranspositionExperiments._load_or_generate_perturbed_state(
                        base_state=base_state,
                        state_file=(states_root_path / f"{perturbed_name}.json"),
                        perturb_size=perturb_size,
                    )
                    states[perturbed_name] = state

        return states

    @staticmethod
    def _load_or_generate_random_state(
        base_map_gs: GameState,
        state_file: Path,
    ) -> GameState:
        """
        Load a state from file if exists; otherwise populate a
        new random one from the given the base map game state.
        """
        if state_file.exists():
            gs = SceneUtils.deserialize_state(state_file.read_text())
        else:
            gs = StatePopulator.populate_state_from_map(base_map_gs)
            state_file.write_text(SceneUtils.serialize_state(gs, indent=2))
        return gs

    @staticmethod
    def _load_or_generate_perturbed_state(
        base_state: GameState,
        state_file: Path,
        perturb_size: float,
    ) -> GameState:
        """
        Load a state from file if exists; otherwise return
        a new perturbed state from the given base state.
        """
        if state_file.exists():
            gs = SceneUtils.deserialize_state(state_file.read_text())
        else:
            gs = StatePopulator.get_perturbed_state(
                base_state,
                size=perturb_size,
            )
            state_file.write_text(SceneUtils.serialize_state(gs, indent=2))

        return gs
