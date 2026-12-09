from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from flanker_core.gamestate import GameState


class TreeRunner:

    @staticmethod
    def _generate_states_from_maps(
        n_states: int,
        map: str,
    ) -> dict[str, GameState]:
        return {
            f"{map}-{i}": StatePopulator.get_state_from_map(
                SceneUtils.get_game_state(
                    scene_names=[map],
                ),
                initiative="random",
            )
            for i in range(n_states)
        }
