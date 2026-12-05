from common.scene_utils import SceneUtils
from flanker_core.serializer import Serializer

if __name__ == "__main__":
    component_types = list(SceneUtils.get_component_types())
    schema = Serializer.get_entities_json_schema(component_types)
    with open("./scripts/outputs/scene-schema.json", "w") as f:
        f.write(schema)
