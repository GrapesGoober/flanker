from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from flanker_ai.config_models import SearchPolicyConfig
from flanker_core.gamestate import GameState
from flanker_core.models.actions import Action
from pydantic import BaseModel


class TreeExperimentSetConfig(BaseModel):
    """Input config model for entire game tree experiment-set."""

    target_n_tests: int
    map: str
    target: Literal["local"] | str
    max_workers: int
    ground_truth_method: SearchPolicyConfig
    testing_method: SearchPolicyConfig


@dataclass
class TreeExperiment:
    experiment_name: str
    target_n_tests: int
    map: str
    ground_truth_method: SearchPolicyConfig
    testing_method: SearchPolicyConfig
    target_url: Literal["local"] | str


@dataclass
class TreeTest:
    experiment_name: str
    gs: GameState
    ground_truth_method: SearchPolicyConfig
    testing_method: SearchPolicyConfig


class TreeTestResult(BaseModel):
    experiment_name: str
    ground_truth_result: TreeResult
    testing_method_result: TreeResult


@dataclass
class TreeResult:
    action: Action
    action_runtime_seconds: float
    tree_size_nodes: int
