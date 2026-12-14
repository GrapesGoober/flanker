from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from flanker_ai.config_models import SearchPolicyConfig, TranspositionScheme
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
class TestInputKey:
    map_name: str
    state_population_name: Literal["base-state"] | tuple[Literal["perturb"], int]
    state_index: int
