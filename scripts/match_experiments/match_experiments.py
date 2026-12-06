import random
from copy import deepcopy
from dataclasses import dataclass
from itertools import product
from multiprocessing import Lock
from multiprocessing.synchronize import Lock as LockType
from pathlib import Path
from time import sleep
from typing import Literal

import requests
from common.scene_utils import SceneUtils
from common.task_pooler import TaskPooler
from flanker_ai.ai_match import AiMatch
from flanker_ai.config_models import AiConfigComponent
from flanker_core.gamestate import GameState
from flanker_core.models.components import InitiativeState
from match_experiments.experiment_models import (
    AiActionResultRecordModel,
    AiSearchLogRecordModel,
    MatchExperimentMetadata,
    MatchExperimentSetConfig,
    MatchResultRecordModel,
)
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


@dataclass
class _ExperimentConfig:
    """Input config model for running a many matches."""

    name: str
    gs: GameState
    n_matches: int
    target: Literal["local"] | str


@dataclass
class _MatchConfig:
    """Input config model for running a single match."""

    name: str
    gs: GameState
    n_matches: int
    target: Literal["local"] | str


class _CamelCaseConfig:
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class _AiSearchLogApiResponse(BaseModel, _CamelCaseConfig):
    tree_size: int
    tree_depth: int


class _AiActionResultApiResponse(BaseModel, _CamelCaseConfig):
    faction: InitiativeState.Faction
    action_runtime_seconds: float
    policy_log: _AiSearchLogApiResponse | None


class _MatchResultApiResponse(BaseModel, _CamelCaseConfig):
    """Response model from WebAPI, kept separate from MatchResult."""

    winner: InitiativeState.Faction | None
    total_runtime_seconds: float
    action_results: list[_AiActionResultApiResponse]
    json_state: str


class MatchExperiments:
    @staticmethod
    def run_match_experiments() -> None:
        results_root_path = "./scripts/outputs/match-experiment-results/"
        log_file_path = Path(results_root_path) / "run_ai_experiment.log"
        log_file_path.parent.mkdir(parents=True, exist_ok=True)

        experiment_set = MatchExperiments._get_config(
            config_path="./scripts/configs/match-experiment-config.json",
        )
        experiments = MatchExperiments._get_experiments(experiment_set)

        for experiment in experiments:
            MatchExperiments._init_metadata_file(experiment, results_root_path)

        matches = MatchExperiments._get_matches(experiments, results_root_path)
        random.shuffle(matches)

        # For local, parallelize using CPU.
        # For running this in cloud, concurrent using threads.
        pool_method = "thread"
        if experiment_set.target == "local":
            pool_method = "process"

        log_lock: LockType = Lock()
        TaskPooler.configure_logging(str(log_file_path), log_lock)

        # Run and record all matches
        with TaskPooler.get_pool(
            pool_method=pool_method,
            max_workers=experiment_set.max_workers,
            log_file_path=log_file_path,
            log_lock=log_lock,
        ) as p:
            results = p.imap_unordered(MatchExperiments._run_match, matches)
            for match_result in results:
                result, match_config = match_result
                TaskPooler.log_message(f"    {match_config.name} done, tallying")
                experiment_metadata = MatchExperiments._get_metadata(
                    experiment_name=match_config.name,
                    results_root_path=results_root_path,
                )
                if experiment_metadata.n_matches == match_config.n_matches:
                    continue
                experiment_metadata.n_matches += 1
                MatchExperiments._update_metadata(
                    experiment_name=match_config.name,
                    metadata=experiment_metadata,
                    results_root_path=results_root_path,
                )
                MatchExperiments._append_results(
                    experiment_name=match_config.name,
                    result=result,
                    results_root_path=results_root_path,
                )

    @staticmethod
    def _get_config(config_path: str) -> MatchExperimentSetConfig:
        with open(config_path, "r") as f:
            return MatchExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _run_match(
        match_config: _MatchConfig,
    ) -> tuple[MatchResultRecordModel, _MatchConfig]:
        TaskPooler.log_message(f"Running match {match_config.name}")

        # Run locally if config says so
        if match_config.target == "local":
            result = AiMatch.run_match(match_config.gs)
            match_result = MatchResultRecordModel(
                winner=result.winner,
                total_runtime_seconds=result.total_runtime_seconds,
                action_results=[
                    AiActionResultRecordModel(
                        faction=result.faction,
                        action_runtime_seconds=result.action_runtime_seconds,
                        policy_log=(
                            AiSearchLogRecordModel(
                                tree_size=result.policy_log.tree_size,
                                tree_depth=result.policy_log.tree_depth,
                            )
                            if result.policy_log
                            else None
                        ),
                    )
                    for result in result.action_results
                ],
            )

        # Otherwise, assume the match.target is a Flanker WebAPI URL
        else:
            scene_data = SceneUtils.serialize_state(match_config.gs)
            response: requests.Response | None = None
            # Keep retrying requests if it fails
            while True:
                try:
                    response = requests.post(
                        f"{match_config.target}/api/rpc/game/get-ai-match",
                        data=scene_data,
                    )
                    response.raise_for_status()
                    break

                except requests.RequestException as e:
                    TaskPooler.log_message(f"Request had error {e}")
                    TaskPooler.log_message(
                        f"Rerunning {match_config.name} in 30 seconds"
                    )
                    sleep(30)

            result = _MatchResultApiResponse.model_validate_json(response.text)
            match_result = MatchResultRecordModel(
                winner=result.winner,
                total_runtime_seconds=result.total_runtime_seconds,
                action_results=[
                    AiActionResultRecordModel(
                        faction=result.faction,
                        action_runtime_seconds=result.action_runtime_seconds,
                        policy_log=(
                            AiSearchLogRecordModel(
                                tree_size=result.policy_log.tree_size,
                                tree_depth=result.policy_log.tree_depth,
                            )
                            if result.policy_log
                            else None
                        ),
                    )
                    for result in result.action_results
                ],
            )

        return (match_result, match_config)

    @staticmethod
    def _get_experiments(
        experiment_set: MatchExperimentSetConfig,
    ) -> list[_ExperimentConfig]:
        return [
            _ExperimentConfig(
                name="-".join(name for name in scene_names),
                gs=SceneUtils.get_game_state(list(scene_names)),
                n_matches=experiment_set.n_matches,
                target=experiment_set.target,
            )
            for scene_names in product(
                experiment_set.scene_configs,
                experiment_set.blue_configs,
                experiment_set.red_configs,
                experiment_set.match_settings,
            )
        ]

    @staticmethod
    def _get_matches(
        experiments: list[_ExperimentConfig],
        results_root_path: str,
    ) -> list[_MatchConfig]:
        matches: list[_MatchConfig] = []
        for experiment in experiments:
            current_tally = MatchExperiments._get_metadata(
                experiment.name,
                results_root_path,
            )
            remaining_matches = max(
                0,
                experiment.n_matches - current_tally.n_matches,
            )
            # TODO: should there be an explicit precompute stage
            # so that each match can be quicker? Need some flat
            # serializable precomputation.
            gs = deepcopy(experiment.gs)
            for _ in range(remaining_matches):
                matches.append(
                    _MatchConfig(
                        name=experiment.name,
                        gs=gs,
                        n_matches=experiment.n_matches,
                        target=experiment.target,
                    )
                )

        return matches

    @staticmethod
    def _init_metadata_file(
        experiment_config: _ExperimentConfig,
        results_root_path: str,
    ) -> None:
        file_path = Path(results_root_path) / f"{experiment_config.name}-metadata.json"

        # If data already exists, avoid rerunning (need a manual file delete)
        if Path(file_path).is_file():
            return

        # Record AI configs as metadata
        blue_config: AiConfigComponent | None = None
        red_config: AiConfigComponent | None = None
        for _, ai_config in experiment_config.gs.query(AiConfigComponent):
            match ai_config.faction:
                case InitiativeState.Faction.BLUE:
                    blue_config = ai_config
                case InitiativeState.Faction.RED:
                    red_config = ai_config
        if blue_config == None or red_config == None:
            raise Exception(f"AI configs missing!")

        # Save file
        with open(file_path, "w") as f:
            f.write(
                MatchExperimentMetadata(
                    n_matches=0,
                    blue_config=blue_config,
                    red_config=red_config,
                ).model_dump_json(indent=2)
            )

    @staticmethod
    def _get_metadata(
        experiment_name: str,
        results_root_path: str,
    ) -> MatchExperimentMetadata:
        file_path = Path(results_root_path) / f"{experiment_name}-metadata.json"
        if not Path(file_path).is_file():
            raise Exception(f"Metadata file for {experiment_name} does not exist")

        with open(file_path, "r") as f:
            file_data = f.read()
            if file_data == "":
                raise Exception(f"{file_path} file empty?!")
            return MatchExperimentMetadata.model_validate_json(file_data)

    @staticmethod
    def _update_metadata(
        experiment_name: str,
        metadata: MatchExperimentMetadata,
        results_root_path: str,
    ) -> None:
        file_path = Path(results_root_path) / f"{experiment_name}-metadata.json"
        if not Path(file_path).is_file():
            raise Exception(f"Metadata file for {experiment_name} does not exist")

        # Save file
        with open(file_path, "w") as f:
            f.write(metadata.model_dump_json(indent=2))

    @staticmethod
    def _append_results(
        experiment_name: str,
        result: MatchResultRecordModel,
        results_root_path: str,
    ) -> None:
        # TODO: Open once outside the stream loop to reduce IO overhead and disk wear.
        file_path = Path(results_root_path) / f"{experiment_name}.jsonl"
        with open(file_path, "a") as f:
            f.write(result.model_dump_json())
            f.write("\n")
