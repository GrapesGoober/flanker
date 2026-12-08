from typing import Annotated, Literal, Union
from uuid import UUID

from flanker_core.models.vec2 import Vec2
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelCaseConfig:
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class MoveActionModel(BaseModel, CamelCaseConfig):
    """API model for a unit's move action."""

    action_type: Literal["MoveActionModel"] = "MoveActionModel"
    unit_id: UUID
    to: Vec2


class FireActionModel(BaseModel, CamelCaseConfig):
    """API model for a unit's fire action."""

    action_type: Literal["FireActionModel"] = "FireActionModel"
    unit_id: UUID
    target_id: UUID


class AssaultActionModel(BaseModel, CamelCaseConfig):
    """API model for a unit's assault action."""

    action_type: Literal["AssaultActionModel"] = "AssaultActionModel"
    unit_id: UUID
    target_id: UUID


class PivotActionModel(BaseModel, CamelCaseConfig):
    """API model for a unit's pivot action."""

    action_type: Literal["PivotActionModel"] = "PivotActionModel"
    unit_id: UUID
    to: Vec2


class RallyActionModel(BaseModel, CamelCaseConfig):
    """API model for a unit's rally action."""

    action_type: Literal["RallyActionModel"] = "RallyActionModel"
    unit_id: UUID


type ActionModel = Annotated[
    Union[
        MoveActionModel,
        PivotActionModel,
        FireActionModel,
        AssaultActionModel,
        RallyActionModel,
    ],
    Field(discriminator="action_type"),
]
