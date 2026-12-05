from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from flanker_ai.config_models import SearchPolicyConfig
from flanker_core.gamestate import GameState
from pydantic import BaseModel


class TreeExperimentSetConfig(BaseModel):
    """Input config model for entire game tree experiment-set."""

    target_n_tests: int
    map: str
    target_url: Literal["local"] | str
    ground_truth_method: SearchPolicyConfig
    testing_method: SearchPolicyConfig


@dataclass
class TreeExperimentMetadata: ...


@dataclass
class TreeExperiment:
    metadata: TreeExperimentMetadata


@dataclass
class TreeTest:
    gs: GameState
