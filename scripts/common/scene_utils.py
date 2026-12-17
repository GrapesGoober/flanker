from dataclasses import is_dataclass
from inspect import isclass
from typing import Any, Iterable
from uuid import UUID

from flanker_ai.config_models import AiConfigComponent
from flanker_core.gamestate import GameState
from flanker_core.models import components
from flanker_core.serializer import Serializer
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class SceneUtils:
    class SceneManifest(BaseModel):
        model_config = ConfigDict(
            alias_generator=to_camel,
            populate_by_name=True,
        )
        scene_paths: dict[str, str]

    @staticmethod
    def get_component_types() -> Iterable[type]:
        "Get component types needed for serialization."

        for _, cls in vars(components).items():
            if isclass(cls) and is_dataclass(cls):
                yield cls
        yield AiConfigComponent

    @staticmethod
    def get_game_state(
        scene_names: list[str],
    ) -> GameState:
        "Get a game state from combining a list of scenes."

        component_types = list(SceneUtils.get_component_types())
        entities: dict[UUID, Any] = {}

        with open("./scenes/manifest.json", "r") as f:
            manifest = SceneUtils.SceneManifest.model_validate_json(f.read())

        paths = [manifest.scene_paths[name] for name in scene_names]

        for path in paths:
            with open(path, "r") as f:
                entities.update(
                    Serializer.deserialize(
                        json_data=f.read(),
                        component_types=component_types,
                    )
                )

        gs = GameState.load(entities)

        return gs

    @staticmethod
    def serialize_state(
        gs: GameState,
        indent: int | None = None,
    ) -> str:
        "Serialize a game state into JSON string."

        component_types = [
            component_type
            for _, component_type in vars(components).items()
            if isclass(component_type) and is_dataclass(component_type)
        ]
        component_types.append(AiConfigComponent)
        return Serializer.serialize(
            entities=gs.dump(),
            component_types=component_types,
            indent=indent,
        )

    @staticmethod
    def deserialize_state(
        json_data: str,
    ) -> GameState:
        "Load a game state from state's JSON string."

        return GameState.load(
            Serializer.deserialize(
                json_data=json_data,
                component_types=list(SceneUtils.get_component_types()),
            )
        )
