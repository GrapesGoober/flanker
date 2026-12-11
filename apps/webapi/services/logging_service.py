from flanker_core.gamestate import GameState
from webapi.models.action_models import ActionLogModel
from webapi.models.components import LogRecords


class LoggingService:

    @staticmethod
    def log(gs: GameState, log_model: ActionLogModel) -> None:
        if results := gs.query(LogRecords):
            _, log_records = results[0]
        else:
            gs.add_entity(log_records := LogRecords([]))

        log_records.logs.append(log_model)

    @staticmethod
    def get_logs(gs: GameState) -> list[ActionLogModel]:
        if results := gs.query(LogRecords):
            _, log_records = results[0]
            return log_records.logs
        return []

    @staticmethod
    def clear_logs(gs: GameState) -> None:
        if results := gs.query(LogRecords):
            _, log_records = results[0]
            log_records.logs = []
