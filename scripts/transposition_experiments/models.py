from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from flanker_ai.config_models import SearchPolicyConfig, TranspositionScheme
from flanker_core.gamestate import GameState
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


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
    map_name: str
    perturb_size: int
    state_a: GameState
    state_b: GameState
    tree_a_payoff: float
    tree_b_payoff: float


@dataclass(frozen=True)
class TranspositionTestKey:
    """
    A stringifiable identifier of a transposition test, as a pair of 2 states.
    The pairing keeps `state_a` as the base state, and `state_b` as perturbed,
    both the same map. Use this as uniqueness identifier.
    """

    key_methods_name: str
    map_name: str
    perturb_size: int

    def __str__(self) -> str:
        return f"{self.key_methods_name}-perturb-{self.perturb_size}-{self.map_name}"


@dataclass
class TranspositionTest:
    test_key: TranspositionTestKey
    state_a: GameState
    state_b: GameState
    tree_a_payoff: float
    tree_b_payoff: float
    key_methods: list[TranspositionScheme.ALL]
    target: Literal["local"] | str


class TranspositionExperimentMetadata(BaseModel):
    test_key: TranspositionTestKey
    key_methods: list[TranspositionScheme.ALL]
    n_tests: int
    target_n_tests: int


class TranspositionTestResult(BaseModel):
    key_is_same: bool
    tree_a_payoff: float
    tree_b_payoff: float


class _ApiCamelCaseConfig:
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class ApiTranspositionTestRequest(BaseModel, _ApiCamelCaseConfig):
    """Request model for transposition experiment tests."""

    state_a: str
    state_b: str
    key_methods: list[TranspositionScheme.ALL]


class ApiTranspositionTestResponse(BaseModel, _ApiCamelCaseConfig):
    """Response model for transposition experiment tests."""

    key_is_same: bool
