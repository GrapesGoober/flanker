from flanker_core.models.actions import (
    Action,
    AssaultAction,
    FireAction,
    MoveAction,
    PivotAction,
    RallyAction,
)
from tree_experiments.action_models import (
    ActionModel,
    AssaultActionModel,
    FireActionModel,
    MoveActionModel,
    PivotActionModel,
    RallyActionModel,
)


class ActionMapper:

    @staticmethod
    def map_action_to_model(
        action: Action,
    ) -> ActionModel:
        match action:
            case MoveAction():
                return MoveActionModel(
                    action_type="MoveActionModel",
                    unit_id=action.unit_id,
                    to=action.to,
                )
            case PivotAction():
                return PivotActionModel(
                    action_type="PivotActionModel",
                    unit_id=action.unit_id,
                    to=action.to,
                )
            case FireAction():
                return FireActionModel(
                    action_type="FireActionModel",
                    unit_id=action.unit_id,
                    target_id=action.target_id,
                )
            case AssaultAction():
                return AssaultActionModel(
                    action_type="AssaultActionModel",
                    unit_id=action.unit_id,
                    target_id=action.target_id,
                )
            case RallyAction():
                return RallyActionModel(
                    action_type="RallyActionModel",
                    unit_id=action.unit_id,
                )
