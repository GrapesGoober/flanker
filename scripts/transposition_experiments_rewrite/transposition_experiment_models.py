from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from flanker_ai.config_models import SearchPolicyConfig, TranspositionScheme
from flanker_core.gamestate import GameState
from pydantic import BaseModel


class TranspositionExperimentSetConfig(BaseModel):
    """Input config model for entire transposition experiment-set run."""

    target_n_tests: int
    maps: list[str]
    state_perturb_sizes: list[int]
    transposition_key_methods: dict[str, list[TranspositionScheme.ALL]]
    max_workers: int
    game_tree_method: SearchPolicyConfig
    target: Literal["local"] | str


@dataclass(frozen=True)
class StateKey:
    map_name: str
    state_type: Literal["base"] | tuple[Literal["perturb"], int]
    state_index: int

    def __str__(self) -> str:
        match self.state_type:
            case "base":
                type_name = "base"
            case ("perturb", perturb_size):
                type_name = f"perturb-{perturb_size}"
        return f"{self.map_name}-{type_name}-state-{self.state_index}"


@dataclass
class GroundTruthTreeTask:
    state_key: StateKey
    state: GameState
    target: Literal["local"] | str


class GroundTruthTreeResult(BaseModel):
    state_key: StateKey
    payoff_value: float


@dataclass
class StatePairs:
    state_a: GameState
    state_b: GameState
    tree_a_payoff: float
    tree_b_payoff: float
