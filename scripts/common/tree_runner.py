from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from time import sleep
from typing import Callable, Iterable, Literal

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

    @dataclass
    class TreeTask:
        tree_name: str
        state_name: str
        gs: GameState

    class TreeResult(BaseModel):
        tree_name: str
        state_name: str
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

    # TODO: I don't like how random states have 2 modes,
    # with either random initiative or based on another base_states.
    # I'd rather just use perturbation for this...
    @staticmethod
    def load_or_generate_random_states(
        map_name: str,
        states_path: Path,
        n_states: int,
        base_states: dict[str, GameState] | None = None,
    ) -> dict[str, GameState]:
        """
        Loads `n_states` states named `<map_name>-<i>` from `states_path`
        if that file exists; otherwise generated anew and saved.

        If `base_states` is given, a generated state takes the initiative
        of the state with the same name in it; otherwise initiative is random.
        """
        states_path.mkdir(parents=True, exist_ok=True)

        state_inputs: dict[str, GameState] = {}
        for i in range(n_states):
            state_name = f"{map_name}-{i}"
            state_file = states_path / f"{state_name}.json"

            if state_file.exists():
                gs = SceneUtils.deserialize_state(state_file.read_text())
            else:
                initiative: InitiativeState.Faction | Literal["random"] = "random"
                if base_states is not None:
                    initiative = ActionSystem.get_initiative(base_states[state_name])
                gs = StatePopulator.get_state_from_map(
                    SceneUtils.get_game_state(scene_names=[map_name]),
                    initiative=initiative,
                )
                state_file.write_text(SceneUtils.serialize_state(gs))

            state_inputs[state_name] = gs

        return state_inputs

    @staticmethod
    def load_or_generate_perturbed_states(
        base_states: dict[str, GameState],
        states_path: Path,
        perturbation_size: float,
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
                    size=perturbation_size,
                )
                state_file.write_text(SceneUtils.serialize_state(gs))

            perturbed_states[state_name] = gs

        return perturbed_states

    @staticmethod
    def get_tree_tasks_if_not_exist(
        state_inputs: dict[str, GameState],
        tree_methods: dict[str, SearchPolicyConfig],
        results_root_path: Path,
    ) -> list[TreeTask]:
        """
        Gets a tree task for all state inputs and tree methods.
        Does not generate a task if the exact tree result already exists.
        """
        existing_tasks: set[tuple[str, str]] = {
            (result.tree_name, result.state_name)
            for tree_name in tree_methods
            for result in TreeRunner._load_tree_results(
                results_root_path / f"{tree_name}.jsonl"
            )
        }
        return [
            TreeRunner.TreeTask(
                tree_name=tree_name,
                state_name=state_name,
                gs=TreeRunner._add_ai_configs(state, tree_method),
            )
            for tree_name, tree_method in tree_methods.items()
            for state_name, state in state_inputs.items()
            if (tree_name, state_name) not in existing_tasks
        ]

    @staticmethod
    def _load_tree_results(
        result_path: Path,
    ) -> Iterable[TreeResult]:
        """
        Returns tree results from file, none if exists.
        """
        if not result_path.exists():
            return
        with result_path.open("r") as results_file:
            for line in results_file:
                if not line.strip():
                    continue
                yield TreeRunner.TreeResult.model_validate_json(line)

    @staticmethod
    def run_tree_task(
        tree_task: TreeTask,
    ) -> TreeResult:
        """
        Run an individual tree task and return its result.
        """

        initiative = ActionSystem.get_initiative(tree_task.gs)
        result = AiSystem.perform_action(tree_task.gs, initiative)
        if result is None:
            raise RuntimeError("AI can't perform action!")
        if result.policy_log is None:
            raise RuntimeError("Expects a search policy log from AI.")
        return TreeRunner.TreeResult(
            tree_name=tree_task.tree_name,
            state_name=tree_task.state_name,
            action=ActionMapper.map_action_to_model(result.action),
            action_runtime_seconds=result.action_runtime_seconds,
            tree_size_nodes=result.policy_log.tree_size,
            payoff_value=result.policy_log.action_value,
        )

    @staticmethod
    def run_tree_task_api_call(
        tree_task: TreeTask,
        target_url: str,
        logging_callback: Callable[[str], None],
    ) -> TreeResult:
        """
        Run an individual tree task via an API call, and return its result.
        """

        request_model = TreeRunner._ApiTreeResultRequest(
            state=SceneUtils.serialize_state(tree_task.gs),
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
                logging_callback(f"Tree task request had error {e}")
                logging_callback(
                    f"Rerunning {tree_task.tree_name}, {tree_task.state_name}"
                    f"in {delay_seconds} seconds..."
                )
                sleep(delay_seconds)
                delay_seconds *= 2
        api_result = TreeRunner._ApiTreeResultResponse.model_validate_json(
            response.text
        )
        return TreeRunner.TreeResult(
            tree_name=tree_task.tree_name,
            state_name=tree_task.state_name,
            action=api_result.action,
            action_runtime_seconds=api_result.action_runtime_seconds,
            tree_size_nodes=api_result.tree_size_nodes,
            payoff_value=api_result.payoff_value,
        )

    @staticmethod
    def _add_ai_configs(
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

    @staticmethod
    def record_tree_test_result(
        tree_name: str,
        result: TreeResult,
        results_root_path: Path,
    ) -> None:
        result_path = results_root_path / f"{tree_name}.jsonl"
        with result_path.open("a") as results_file:
            results_file.write(result.model_dump_json())
            results_file.write("\n")
