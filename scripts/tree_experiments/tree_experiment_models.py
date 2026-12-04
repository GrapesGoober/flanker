from __future__ import annotations

from flanker_ai.config_models import SearchPolicyConfig
from pydantic import BaseModel


class TreeExperimentSetConfig(BaseModel):
    """Input config model for entire game tree experiment-set."""

    target_n_tests: int
    game_tree_method: SearchPolicyConfig
