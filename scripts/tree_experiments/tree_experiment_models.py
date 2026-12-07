from dataclasses import dataclass
from typing import Literal

from flanker_ai.config_models import SearchPolicyConfig
from flanker_core.gamestate import GameState
from pydantic import BaseModel
from tree_experiments.action_models import ActionModel


class TreeExperimentSetConfig(BaseModel):
    """Input config model for entire game tree experiment-set."""

    target_n_tests: int
    map: str
    target: Literal["local"] | str
    max_workers: int
    tree_methods: dict[str, SearchPolicyConfig]
    ground_truth_method: str


@dataclass
class GameStateInput:
    state_name: str
    gs: GameState


@dataclass
class GameTreeTask:
    tree_name: str
    state_name: str
    gs: GameState
    tree_method: SearchPolicyConfig
    target: Literal["local"] | str


class GameTreeTaskResult(BaseModel):
    tree_name: str
    state_name: str
    action: ActionModel
    action_runtime_seconds: float
    tree_size_nodes: int
