from dataclasses import dataclass
from uuid import UUID

import pytest
from flanker_core.gamestate import GameState
from flanker_core.models.actions import MoveAction
from flanker_core.models.components import (
    CombatUnit,
    InitiativeState,
    MoveControls,
    TerrainFeature,
    Transform,
)
from flanker_core.models.vec2 import Vec2
from flanker_core.systems.action_system import ActionSystem
from flanker_core.systems.los_system import LosSystem


@dataclass
class Fixture:
    gs: GameState
    spotter_id: UUID
    target_id: UUID
    spotter_transform: Transform
    target_transform: Transform


@pytest.fixture
def fixture() -> Fixture:
    gs = GameState()
    gs.add_entity(InitiativeState())
    # Two entities
    target_id = gs.add_entity(
        target_transform := Transform(position=Vec2(0, -10)),
        CombatUnit(
            faction=InitiativeState.Faction.BLUE,
            status=CombatUnit.Status.ACTIVE,
        ),
        MoveControls(),
    )
    spotter_id = gs.add_entity(
        spotter_transform := Transform(position=Vec2(15, 10)),
        CombatUnit(
            faction=InitiativeState.Faction.BLUE,
            status=CombatUnit.Status.ACTIVE,
        ),
        MoveControls(),
    )

    # 10x10 opaque box
    gs.add_entity(
        Transform(position=Vec2(0, 0), degrees=0),
        TerrainFeature(
            vertices=[
                Vec2(0, 0),
                Vec2(10, 0),
                Vec2(10, 10),
                Vec2(0, 10),
            ],
            terrain_type=TerrainFeature.TerrainType.FOREST,
        ),
    )
    # 5x5 opaque box to the left
    gs.add_entity(
        Transform(position=Vec2(0, 0), degrees=0),
        TerrainFeature(
            vertices=[
                Vec2(-5, 0),
                Vec2(-10, 0),
                Vec2(-10, 5),
                Vec2(-5, 5),
            ],
            terrain_type=TerrainFeature.TerrainType.FOREST,
        ),
    )

    return Fixture(
        gs=gs,
        spotter_id=spotter_id,
        target_id=target_id,
        spotter_transform=spotter_transform,
        target_transform=target_transform,
    )


def test_no_los(fixture: Fixture) -> None:
    has_los = LosSystem.has_los(
        fixture.gs,
        fixture.spotter_transform.position,
        fixture.target_transform.position,
    )
    assert has_los == False, "Expects no LOS found"


def test_los(fixture: Fixture) -> None:
    ActionSystem.perform(
        fixture.gs,
        MoveAction(fixture.target_id, Vec2(6, -10)),
    )
    has_los = LosSystem.has_los(
        fixture.gs,
        fixture.spotter_transform.position,
        fixture.target_transform.position,
    )
    assert has_los == True, "Expects LOS as target in open view"


def test_los_target_inside_terrain(fixture: Fixture) -> None:
    ActionSystem.perform(
        fixture.gs,
        MoveAction(fixture.target_id, Vec2(5, 1)),
    )
    has_los = LosSystem.has_los(
        fixture.gs,
        fixture.spotter_transform.position,
        fixture.target_transform.position,
    )
    assert has_los == True, "Expects LOS as target in terrain"


def test_los_source_inside_terrain(fixture: Fixture) -> None:
    ActionSystem.perform(
        fixture.gs,
        MoveAction(fixture.spotter_id, Vec2(9, 9)),
    )
    has_los = LosSystem.has_los(
        fixture.gs,
        fixture.spotter_transform.position,
        fixture.target_transform.position,
    )
    assert has_los == True, "Expects LOS as source in terrain"


def test_los_both_inside_terrain(fixture: Fixture) -> None:
    ActionSystem.perform(
        fixture.gs,
        MoveAction(fixture.spotter_id, Vec2(9, 9)),
    )
    ActionSystem.perform(
        fixture.gs,
        MoveAction(fixture.target_id, Vec2(-6, 4)),
    )
    has_los = LosSystem.has_los(
        fixture.gs,
        fixture.spotter_transform.position,
        fixture.target_transform.position,
    )
    assert has_los == True, "Expects LOS as both are in terrain"
