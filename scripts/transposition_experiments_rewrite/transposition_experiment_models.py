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
    """
    A stringifiable identifier of a state. Use this as uniqueness identity.
    """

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
class StatePair:
    # TODO: Should there be a state pair identifier? Like map, perturb? No index?
    # The base-and-perturbed-state pairing is structured, so define that structuring?
    state_a_key: StateKey
    state_b_key: StateKey
    state_a: GameState
    state_b: GameState
    tree_a_payoff: float
    tree_b_payoff: float


@dataclass
class TranspositionTest:
    experiment_name: str
    state_a: GameState
    state_b: GameState
    tree_a_payoff: float
    tree_b_payoff: float
    key_methods: list[TranspositionScheme.ALL]
    target: Literal["local"] | str


class TranspositionExperimentMetadata(BaseModel):
    # TODO: remove the implicit naming. Use a dataclass like StateKey.
    name: str
    state_perturb_size: int
    key_method_name: str
    key_methods: list[TranspositionScheme.ALL]
    map_name: str
    n_tests: int
    target_n_tests: int
