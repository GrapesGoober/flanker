from flanker_ai.config_models import TranspositionScheme
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from webapi.models.action_models import ActionModel


class CamelCaseConfig:
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class TranspositionTestRequest(BaseModel, CamelCaseConfig):
    """Request model for transposition experiment tests."""

    state_a: str
    state_b: str
    key_methods: list[TranspositionScheme.ALL]


class TranspositionTestResponse(BaseModel, CamelCaseConfig):
    """Response model for transposition experiment tests."""

    key_is_same: bool


class TreeResultRequest(BaseModel, CamelCaseConfig):
    """Request model for a game-tree result."""

    state: str


class TreeResultResponse(BaseModel, CamelCaseConfig):
    """Response model for a game-tree result."""

    action: ActionModel
    action_runtime_seconds: float
    tree_size_nodes: int
    payoff_value: float
