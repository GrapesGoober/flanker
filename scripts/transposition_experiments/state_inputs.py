from pathlib import Path
from typing import Callable

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from flanker_core.gamestate import GameState
from transposition_experiments.models import (
    StateKey,
    TranspositionExperimentSetConfig,
)


class StateInputs:
    @staticmethod
    def load_or_generate_states(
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

        # TODO: this has duplicate looping logic as get_all_transposition_tests.
        # This permutation is the heart of this test, so it should be defined
        # somewhere safe.
        for map_name in experiment_set.maps:
            map_gs = SceneUtils.get_game_state(scene_names=[map_name])
            for i in range(experiment_set.target_n_tests):

                # For each map, generate n base states
                base_state_key = StateKey(
                    map_name=map_name,
                    state_type="base",
                    state_index=i,
                )
                base_state = StateInputs._load_or_generate_state(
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
                    state = StateInputs._load_or_generate_state(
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
