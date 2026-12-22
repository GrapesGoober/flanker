from dataclasses import dataclass
from typing import Literal

from common.tree_runner import TreeRunner
from flanker_ai.config_models import SearchPolicyConfig
from flanker_core.gamestate import GameState
from pydantic import BaseModel


class TreeExperimentSetConfig(BaseModel):
    """Input config model for entire game tree experiment-set."""

    target_n_tests: int
    maps: list[str]
    target: Literal["local"] | str
    max_workers: int
    tree_methods: dict[str, SearchPolicyConfig]
    ground_truth_method: str


@dataclass(frozen=True)
class StateKey:
    """
    A unique identifier of a state input for a game tree.
    """

    map_name: str
    index: int

    def __str__(self) -> str:
        return f"{self.map_name}-state-{self.index}"


@dataclass(frozen=True)
class TreeTaskKey:
    """
    A unique identifier of a game tree.
    """

    tree_method_name: str
    state_key: StateKey

    def __str__(self) -> str:
        return f"{self.tree_method_name}-{self.state_key}"


@dataclass
class GameTreeTask:
    tree_key: TreeTaskKey
    gs: GameState
    target: Literal["local"] | str


class GameTreeResult(BaseModel):
    tree_key: TreeTaskKey
    tree_result: TreeRunner.TreeResult
