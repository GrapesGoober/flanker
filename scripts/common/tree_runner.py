from copy import deepcopy
from pathlib import Path
from time import sleep
from typing import Callable

import requests
from common.action_mapper import ActionMapper
from common.action_models import ActionModel
from common.scene_utils import SceneUtils
from common.state_populator import StatePopulator
from flanker_ai.ai_system import AiSystem
from flanker_ai.config_models import AiConfigComponent, SearchPolicyConfig
from flanker_core.gamestate import GameState
from flanker_core.models.components import InitiativeState
from flanker_core.systems.action_system import ActionSystem
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class TreeRunner:

    class TreeResult(BaseModel):
        action: ActionModel
        action_runtime_seconds: float
        tree_size_nodes: int
        payoff_value: float

    class _ApiCamelCaseConfig:
        model_config = ConfigDict(
            alias_generator=to_camel,
            populate_by_name=True,
            from_attributes=True,
        )

    class _ApiTreeResultRequest(BaseModel, _ApiCamelCaseConfig):
        """Request model for a game-tree result."""

        state: str

    class _ApiTreeResultResponse(BaseModel, _ApiCamelCaseConfig):
        """Response model for a game-tree result."""

        action: ActionModel
        action_runtime_seconds: float
        tree_size_nodes: int
        payoff_value: float

    @staticmethod
    def load_or_generate_random_states(
        map_gs: GameState,
        states_path: Path,
        n_states: int,
    ) -> dict[str, GameState]:
        """
        Loads state from file if exists; otherwise populate a
        new random one from the given map game state.
        """
        states_path.mkdir(parents=True, exist_ok=True)

        state_inputs: dict[str, GameState] = {}
        for i in range(n_states):
            state_name = f"state-{i}"
            state_file = states_path / f"{state_name}.json"

            if state_file.exists():
                gs = SceneUtils.deserialize_state(state_file.read_text())
            else:
                gs = StatePopulator.populate_state_from_map(map_gs)
                state_file.write_text(SceneUtils.serialize_state(gs))

            state_inputs[state_name] = gs

        return state_inputs

    @staticmethod
    def load_or_generate_perturbed_states(
        base_states: dict[str, GameState],
        states_path: Path,
        perturb_size: float,
    ) -> dict[str, GameState]:
        """
        Loads perturbed state for each state name in `base_states`
        if file exists in `states_path`, otherwise generates a perturbed state.
        Returns a new dict with keys, but perturbed states.
        """
        states_path.mkdir(parents=True, exist_ok=True)

        perturbed_states: dict[str, GameState] = {}
        for state_name, base_state in base_states.items():
            state_file = states_path / f"{state_name}.json"

            if state_file.exists():
                gs = SceneUtils.deserialize_state(state_file.read_text())
            else:
                gs = StatePopulator.get_perturbed_state(
                    base_state,
                    size=perturb_size,
                )
                state_file.write_text(SceneUtils.serialize_state(gs))

            perturbed_states[state_name] = gs

        return perturbed_states

    @staticmethod
    def run_tree_task(
        gs: GameState,
    ) -> TreeResult:
        """
        Run an individual tree task and return its result.
        """

        initiative = ActionSystem.get_initiative(gs)
        result = AiSystem.perform_action(gs, initiative)
        if result is None:
            raise RuntimeError("AI can't perform action!")
        if result.policy_log is None:
            raise RuntimeError("Expects a search policy log from AI.")
        return TreeRunner.TreeResult(
            action=ActionMapper.map_action_to_model(result.action),
            action_runtime_seconds=result.action_runtime_seconds,
            tree_size_nodes=result.policy_log.tree_size,
            payoff_value=result.policy_log.action_value,
        )

    @staticmethod
    def run_tree_task_api_call(
        gs: GameState,
        target_url: str,
        on_error_callback: Callable[[Exception, int], None],
    ) -> TreeResult:
        """
        Run an individual tree task via an API call, and return its result.
        """

        request_model = TreeRunner._ApiTreeResultRequest(
            state=SceneUtils.serialize_state(gs),
        )
        response: requests.Response | None = None
        delay_seconds = 30
        while True:  # Keep retrying requests if it fails
            try:
                response = requests.post(
                    f"{target_url}/api/rpc/experiment/get-tree-result",
                    json=request_model.model_dump(),
                )
                response.raise_for_status()
                break
            except requests.RequestException as e:
                on_error_callback(e, delay_seconds)
                sleep(delay_seconds)
                delay_seconds *= 2
        api_result = TreeRunner._ApiTreeResultResponse.model_validate_json(
            response.text
        )
        return TreeRunner.TreeResult(
            action=api_result.action,
            action_runtime_seconds=api_result.action_runtime_seconds,
            tree_size_nodes=api_result.tree_size_nodes,
            payoff_value=api_result.payoff_value,
        )

    @staticmethod
    def add_ai_configs(
        gs: GameState,
        ai_config: SearchPolicyConfig,
    ) -> GameState:
        """
        Returns a copy of game state with AI config.
        """

        gs = deepcopy(gs)

        gs.add_entity(
            AiConfigComponent(
                faction=InitiativeState.Faction.BLUE,
                config=ai_config,
            ),
        )
        gs.add_entity(
            AiConfigComponent(
                faction=InitiativeState.Faction.RED,
                config=ai_config,
            ),
        )
        return gs
