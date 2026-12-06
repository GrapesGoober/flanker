import json

from common.scene_utils import SceneUtils
from flanker_core.serializer import Serializer
from match_experiments.experiment_models import MatchExperimentSetConfig
from transposition_experiments.transposition_experiment_models import (
    TranspositionExperimentSetConfig,
)
from tree_experiments.tree_experiment_models import TreeExperimentSetConfig

if __name__ == "__main__":
    component_types = list(SceneUtils.get_component_types())
    schema = Serializer.get_entities_json_schema(component_types)
    with open("./scripts/outputs/scene-schema.json", "w") as f:
        f.write(schema)

    schema = TreeExperimentSetConfig.model_json_schema()
    with open("./scripts/outputs/tree-experiment-config-schema.json", "w") as f:
        f.write(json.dumps(schema, indent=2))

    schema = TranspositionExperimentSetConfig.model_json_schema()
    with open(
        "./scripts/outputs/transposition-experiment-config-schema.json", "w"
    ) as f:
        f.write(json.dumps(schema, indent=2))

    schema = MatchExperimentSetConfig.model_json_schema()
    with open("./scripts/outputs/match-experiment-config-schema.json", "w") as f:
        f.write(json.dumps(schema, indent=2))
