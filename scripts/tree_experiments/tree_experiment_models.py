from __future__ import annotations

from typing import Literal

from flanker_ai.config_models import SearchPolicyConfig
from pydantic import BaseModel


class TreeExperimentSetConfig(BaseModel):
    """Input config model for entire game tree experiment-set."""

    target_n_tests: int
    maps: list[str]
    target_url: Literal["local"] | str
    ground_truth_method: SearchPolicyConfig
    testing_methods: dict[str, SearchPolicyConfig]
