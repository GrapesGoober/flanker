from datetime import datetime
from multiprocessing.pool import Pool, ThreadPool
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from typing import Literal


class TaskPooler:

    # TODO: are there ways to not make this global?
    # Define this in a scoped context? Context dataclass? Pass down as argument?
    # It needs to be something shared and mutable though.
    _log_file_path: str | None = None
    _log_lock: LockType | None = None

    @staticmethod
    def get_pool(
        pool_method: Literal["process", "thread"],
        max_workers: int,
        log_file_path: Path,
        log_lock: LockType,
    ) -> Pool | ThreadPool:

        # Supports local running or if parallelize in cloud use threads for IO.
        pool_type: type[Pool] | type[ThreadPool]
        match pool_method:
            case "process":
                pool_type = Pool
            case "thread":
                pool_type = ThreadPool

        return pool_type(
            processes=max_workers,
            initializer=TaskPooler.configure_logging,
            initargs=(str(log_file_path), log_lock),
        )

    @staticmethod
    def log_message(
        message: str,
    ) -> None:
        print(message)
        if TaskPooler._log_file_path is None or TaskPooler._log_lock is None:
            raise RuntimeError("Pooled logging has not been configured")

        timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
        with TaskPooler._log_lock:
            with open(TaskPooler._log_file_path, "a") as log_file:
                log_file.write(f"{timestamp}\t{message}\n")

    @staticmethod
    def configure_logging(
        log_file_path: str,
        log_lock: LockType,
    ) -> None:
        TaskPooler._log_file_path = log_file_path
        TaskPooler._log_lock = log_lock
