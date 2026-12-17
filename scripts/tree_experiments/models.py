from dataclasses import dataclass
from typing import Literal

from common.tree_runner import TreeRunner
from flanker_ai.config_models import SearchPolicyConfig
from flanker_core.gamestate import GameState
from pydantic import BaseModel


class TreeExperimentSetConfig(BaseModel):
    """Input config model for entire game tree experiment-set."""

    target_n_tests: int
    map: str
    target: Literal["local"] | str
    max_workers: int
    tree_methods: dict[str, SearchPolicyConfig]
    ground_truth_method: str


@dataclass
class GameTreeRun:
    tree_name: str
    state_name: str
    gs: GameState
    target: Literal["local"] | str


class GameTreeResult(BaseModel):
    tree_name: str
    state_name: str
    tree_result: TreeRunner.TreeResult
