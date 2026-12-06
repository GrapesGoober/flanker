from itertools import product
from pathlib import Path
from typing import Iterable

import matplotlib
import pandas as pd
from flanker_core.models.components import InitiativeState
from match_experiments.experiment_models import (
    AiSearchLogRecordModel,
    MatchExperimentSetConfig,
    MatchResultRecordModel,
)
from plotnine import (
    aes,
    geom_histogram,
    ggplot,
    theme_matplotlib,
)


class VisualizeSearchsize:
    @staticmethod
    def visualize_search_size() -> None:
        # Retrieve the each experiment results
        experiment_set = VisualizeSearchsize._get_config(
            config_path="./scripts/configs/match-experiment-config.json",
        )
        experiment_results_by_name: dict[str, list[MatchResultRecordModel]] = {
            name: list(
                VisualizeSearchsize._get_experiment_result(
                    experiment_name=name,
                    results_root_path="./scripts/outputs/match-experiment-results/",
                )
            )
            for name in VisualizeSearchsize._get_experiment_names(experiment_set)
        }

        # Can only plot from one match settings
        match_setting = experiment_set.match_settings[0]

        # Generate cells of each win rate to render
        BLUE_CONFIG_TO_RENDER = "blue-grid-75-r1"
        df = pd.DataFrame(
            [
                {
                    "scene": scene_name,
                    "blue": BLUE_CONFIG_TO_RENDER,
                    "red": red_config,
                    "search_size": action_result.policy_log.tree_size,
                }
                for scene_name in experiment_set.scene_configs
                for red_config in experiment_set.red_configs
                for match_result in experiment_results_by_name[
                    "-".join(
                        [scene_name, BLUE_CONFIG_TO_RENDER, red_config, match_setting],
                    )
                ]
                for action_result in match_result.action_results
                if isinstance(action_result.policy_log, AiSearchLogRecordModel)
                if action_result.faction == InitiativeState.Faction.BLUE
            ]
        )

        matplotlib.use("tkagg")
        plot = (
            ggplot(df, aes(x="search_size"))
            + geom_histogram(binwidth=1_000)
            + theme_matplotlib()
        )
        plot.show()
        plot.save("scripts/outputs/visualize-grid-search-size.png")

    @staticmethod
    def _get_config(config_path: str) -> MatchExperimentSetConfig:
        with open(config_path, "r") as f:
            return MatchExperimentSetConfig.model_validate_json(f.read())

    @staticmethod
    def _get_experiment_names(
        experiment_set: MatchExperimentSetConfig,
    ) -> list[str]:
        return [
            "-".join(name for name in combination)
            for combination in product(
                experiment_set.scene_configs,
                experiment_set.blue_configs,
                experiment_set.red_configs,
                experiment_set.match_settings,
            )
        ]

    @staticmethod
    def _get_experiment_result(
        experiment_name: str,
        results_root_path: str,
    ) -> Iterable[MatchResultRecordModel]:
        file_path = Path(results_root_path) / f"{experiment_name}.jsonl"
        if not Path(file_path).is_file():
            raise Exception(f"Results file for {experiment_name} does not exist")

        with open(file_path, "r") as f:
            # This file reading is unreliable... need better file IO?
            for line in f:
                yield MatchResultRecordModel.model_validate_json(line)
