from itertools import product
from pathlib import Path

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from flanker_core.gamestate import GameState
from tree_experiments.models import StateKey, TreeExperimentSetConfig


class StateInputs:

    @staticmethod
    def load_or_generate_random_states(
        experiment_set: TreeExperimentSetConfig,
        states_root_folder: Path,
    ) -> dict[StateKey, GameState]:
        """
        Loads states from file if exists, otherwise randomly populate new states.
        """
        states_root_folder.mkdir(parents=True, exist_ok=True)
        states: dict[StateKey, GameState] = {}
        for map_name, index in product(
            experiment_set.maps,
            range(experiment_set.target_n_tests),
        ):
            map_gs = SceneUtils.get_game_state(scene_names=[map_name])
            state_key = StateKey(map_name=map_name, index=index)
            state_file = states_root_folder / f"{state_key}.json"

            if state_file.exists():
                gs = SceneUtils.deserialize_state(state_file.read_text())
            else:
                gs = StatePopulator.populate_state_from_map(map_gs)
                state_file.write_text(SceneUtils.serialize_state(gs, indent=2))

            states[state_key] = gs
        return states
