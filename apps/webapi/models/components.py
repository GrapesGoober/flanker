from dataclasses import dataclass

from webapi.models.action_models import ActionLogModel


@dataclass
class LogRecords:
    """Singleton component contains past action log snapshots."""

    logs: list[ActionLogModel]
