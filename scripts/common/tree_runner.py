from pathlib import Path

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from flanker_core.gamestate import GameState


class TreeRunner:

    @staticmethod
    def load_or_generate_state_inputs(
        map_name: str,
        states_path: Path,
        n_states: int,
    ) -> dict[str, GameState]:
        """
        Loads `n_states` states named `<map_name>-<i>` from `states_path`
        if that file exists; otherwise generated anew and saved.
        """
        states_path.mkdir(parents=True, exist_ok=True)

        state_inputs: dict[str, GameState] = {}
        for i in range(n_states):
            state_name = f"{map_name}-{i}"
            state_file = states_path / f"{state_name}.json"

            if state_file.exists():
                gs = SceneUtils.deserialize_state(state_file.read_text())
            else:
                gs = StatePopulator.get_state_from_map(
                    SceneUtils.get_game_state(scene_names=[map_name]),
                    initiative="random",
                )
                state_file.write_text(SceneUtils.serialize_state(gs))

            state_inputs[state_name] = gs

        return state_inputs
