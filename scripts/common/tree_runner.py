from dataclasses import dataclass
from pathlib import Path

from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from flanker_ai.config_models import SearchPolicyConfig
from flanker_core.gamestate import GameState


class TreeRunner:

    @dataclass
    class TreeTask:
        tree_name: str
        state_name: str
        gs: GameState
        tree_method: SearchPolicyConfig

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

    @staticmethod
    def get_tree_tasks_if_not_exist(
        state_inputs: dict[str, GameState],
        tree_methods: dict[str, SearchPolicyConfig],
        results_root_path: Path,
    ) -> list[TreeTask]:
        """
        Gets a tree task for all state inputs and tree methods.
        Does not generate a task the tree results already exists.
        """
        return [
            TreeRunner.TreeTask(
                tree_name=tree_name,
                state_name=state_name,
                gs=state,
                tree_method=tree_method,
            )
            for tree_name, tree_method in tree_methods.items()
            if not (results_root_path / f"{tree_name}.jsonl").exists()
            for state_name, state in state_inputs.items()
        ]
