import json

from tree_experiment_models import TreeExperimentSetConfig

if __name__ == "__main__":
    schema = TreeExperimentSetConfig.model_json_schema()
    with open("./apps/scripts/outputs/tree-experiment-config-schema.json", "w") as f:
        f.write(json.dumps(schema, indent=2))
