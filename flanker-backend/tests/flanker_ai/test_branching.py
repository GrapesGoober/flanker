from dataclasses import dataclass
from uuid import UUID

import pytest
from flanker_ai.search_states.common.ai_branching_service import (
    AiBranchingService,
)
from flanker_core.gamestate import GameState
from flanker_core.models.actions import (
    Action,
    AssaultAction,
    MoveAction,
)
from flanker_core.models.components import (
    AssaultControls,
    CombatUnit,
    FireControls,
    InitiativeState,
    MapBoundary,
    MoveControls,
    TerrainFeature,
    Transform,
)
from flanker_core.models.outcomes import (
    AssaultOutcomes,
    FireOutcomes,
)
from flanker_core.models.vec2 import Vec2
from flanker_core.systems.move_system import MoveSystem


@dataclass
class Fixture:
    gs: GameState
    unit_move: UUID
    enemy_1: UUID
    enemy_2: UUID


@pytest.fixture
def fixture() -> Fixture:
    gs = GameState()
    # Rifle Squads
    gs.add_entity(InitiativeState())
    unit_move = gs.add_entity(
        MoveControls(),
        CombatUnit(
            faction=InitiativeState.Faction.BLUE,
            status=CombatUnit.Status.ACTIVE,
        ),
        Transform(position=Vec2(0, -10)),
        FireControls(
            fov_degrees=90,
        ),
        AssaultControls(),
    )
    # Have the shooters stand on top of each other,
    # so the reactive fire position is the same
    enemy_1 = gs.add_entity(
        MoveControls(),
        CombatUnit(
            faction=InitiativeState.Faction.RED,
            status=CombatUnit.Status.ACTIVE,
        ),
        FireControls(
            fov_degrees=90,
        ),
        Transform(position=Vec2(15, 20), degrees=-90),
        AssaultControls(),
    )
    enemy_2 = gs.add_entity(
        MoveControls(),
        CombatUnit(
            faction=InitiativeState.Faction.RED,
            status=CombatUnit.Status.ACTIVE,
        ),
        FireControls(
            fov_degrees=90,
        ),
        Transform(position=Vec2(15, 20), degrees=-90),
        AssaultControls(),
    )

    # 10x10 opaque box
    gs.add_entity(
        Transform(position=Vec2(0, 0), degrees=0),
        TerrainFeature(
            vertices=[
                Vec2(0, 0),
                Vec2(10, 0),
                # FIXME: this (10, 10) corner leads to boundary sensitivity.
                # It's quite low level and conceptual, and I don't have a fix.
                #
                # Vec2(10, 10),
                #
                # Just remove it for now, and I'll add it once it's safe.
                Vec2(0, 10),
                Vec2(0, 0),
            ],
            terrain_type=TerrainFeature.TerrainType.FOREST,
        ),
    )
    # 2000x2000 boundary
    gs.add_entity(
        MapBoundary(
            vertices=[
                Vec2(-1000, -1000),
                Vec2(1000, -1000),
                Vec2(1000, 1000),
                Vec2(-1000, 1000),
            ],
        ),
    )

    return Fixture(
        gs=gs,
        unit_move=unit_move,
        enemy_1=enemy_1,
        enemy_2=enemy_2,
    )


def test_copy(fixture: Fixture) -> None:
    new_gs = AiBranchingService.copy(fixture.gs)

    # Check that combat units are copied
    for unit_id, unit, transform, fire_controls in new_gs.query(
        CombatUnit, Transform, FireControls
    ):
        old_unit = fixture.gs.get_component(unit_id, CombatUnit)
        old_transform = fixture.gs.get_component(unit_id, Transform)
        old_fire_controls = fixture.gs.get_component(unit_id, FireControls)

        assert id(old_unit) != id(unit)
        assert id(old_transform) != id(transform)
        assert id(old_fire_controls) != id(fire_controls)

    # Check that terrains are not copied
    for terrain_id, transform, terrain in new_gs.query(Transform, TerrainFeature):
        old_transform = fixture.gs.get_component(terrain_id, Transform)
        old_terrain = fixture.gs.get_component(terrain_id, TerrainFeature)

        assert id(old_transform) != id(transform)
        assert id(old_terrain) == id(terrain)


def test_one_interrupt(fixture: Fixture) -> None:
    move_position = Vec2(20, -10)
    interrupts = MoveSystem.get_interrupt_candidates(
        gs=fixture.gs,
        unit_id=fixture.unit_move,
        to=move_position,
    )

    assert len(interrupts) == 1, "There must be only 1 interrupt"
    assert len(interrupts[0][1]) == 2, "There must be two enemies"


def test_branches(fixture: Fixture) -> None:

    possible_actions: list[Action] = [
        MoveAction(
            unit_id=fixture.unit_move,
            to=Vec2(20, -10),
        ),
        AssaultAction(
            unit_id=fixture.unit_move,
            target_id=fixture.enemy_1,
        ),
        AssaultAction(
            unit_id=fixture.unit_move,
            target_id=fixture.enemy_2,
        ),
    ]

    for action in possible_actions:
        branches = AiBranchingService.get_action_branches(
            gs=fixture.gs,
            action=action,
        )
        total_probability = 0
        for probability, _ in branches:
            total_probability += probability
        assert total_probability == 1, "The total probability must be 1"


def test_assault_branches_override(fixture: Fixture) -> None:
    branches = AiBranchingService.get_assault_branches(
        gs=fixture.gs,
        unit_id=fixture.unit_move,
        target_id=fixture.enemy_1,
    )

    assert branches, "The assault action must generate branches"
    total_probability = 0

    # First, build the branches into a list of signatures for easier testing
    branch_signatures: list[
        tuple[float, tuple[AssaultOutcomes, FireOutcomes | None, FireOutcomes]]
    ] = []
    for probability, branch in branches:
        assault_controls = branch.get_component(fixture.unit_move, AssaultControls)
        enemy_1_fire = branch.get_component(fixture.enemy_1, FireControls)
        enemy_2_fire = branch.get_component(fixture.enemy_2, FireControls)
        assert assault_controls.override is not None
        assert enemy_2_fire.override is not None
        assert enemy_1_fire.override is not None
        branch_signatures.append(
            (
                probability,
                (
                    assault_controls.override,
                    enemy_1_fire.override,
                    enemy_2_fire.override,
                ),
            )
        )
        total_probability += probability
    assert total_probability == 1, "The total probability must be 1"

    # Then, test that all signatures are correct.
    # There are 2 outcomes: success or fail, 50% each.
    for assaut_outcome in [AssaultOutcomes.SUCCESS, AssaultOutcomes.FAIL]:
        assert (
            0.045,
            (assaut_outcome, FireOutcomes.MISS, FireOutcomes.MISS),
        ) in branch_signatures
        assert (
            0.06,
            (assaut_outcome, FireOutcomes.MISS, FireOutcomes.PIN),
        ) in branch_signatures
        assert (
            0.06,
            (assaut_outcome, FireOutcomes.PIN, FireOutcomes.MISS),
        ) in branch_signatures
        assert (
            0.08000000000000002,  # Ugh, floating point
            (assaut_outcome, FireOutcomes.PIN, FireOutcomes.PIN),
        ) in branch_signatures
        assert (
            0.045,
            (assaut_outcome, FireOutcomes.MISS, FireOutcomes.SUPPRESS),
        ) in branch_signatures
        assert (
            0.045,
            (assaut_outcome, FireOutcomes.SUPPRESS, FireOutcomes.MISS),
        ) in branch_signatures
        assert (
            0.045,
            (assaut_outcome, FireOutcomes.SUPPRESS, FireOutcomes.SUPPRESS),
        ) in branch_signatures
        assert (
            0.06,
            (assaut_outcome, FireOutcomes.SUPPRESS, FireOutcomes.PIN),
        ) in branch_signatures
        assert (
            0.06,
            (assaut_outcome, FireOutcomes.PIN, FireOutcomes.SUPPRESS),
        ) in branch_signatures


def test_single_reactive_fire_is_pinned(fixture: Fixture) -> None:

    # Prevent 1 unit from firing, so the state has only 1 other reactive fire
    enemy_unit_1 = fixture.gs.get_component(fixture.enemy_1, CombatUnit)
    enemy_unit_1.status = CombatUnit.Status.SUPPRESSED

    move_action = MoveAction(
        unit_id=fixture.unit_move,
        to=Vec2(20, -10),
    )
    branch = AiBranchingService.get_one_action_branch(
        gs=fixture.gs,
        action=move_action,
    )
    assert branch != None, "The action must be legal and performable"

    # Make sure that the branching makes for a PINNED moving unit
    moving_unit = branch.get_component(fixture.unit_move, CombatUnit)
    assert (
        moving_unit.status == CombatUnit.Status.PINNED
    ), "Expects the moving unit to be pinned from 1 reactive fire."


def test_assault_gets_suppressed(fixture: Fixture) -> None:

    # Prevent 1 unit from firing, so the state has only 1 other reactive fire
    enemy_unit_1 = fixture.gs.get_component(fixture.enemy_1, CombatUnit)
    enemy_unit_1.status = CombatUnit.Status.SUPPRESSED

    move_action = AssaultAction(
        unit_id=fixture.unit_move,
        target_id=fixture.enemy_2,
    )
    branch = AiBranchingService.get_one_action_branch(
        gs=fixture.gs,
        action=move_action,
    )
    assert branch != None, "The action must be legal and performable"

    moving_unit = branch.get_component(fixture.unit_move, CombatUnit)
    assert (
        moving_unit.status == CombatUnit.Status.SUPPRESSED
    ), "Expects assault to have suppressing for single reactive fire."


def test_double_reactive_fire_avoidance(fixture: Fixture) -> None:
    move_action = MoveAction(
        unit_id=fixture.unit_move,
        to=Vec2(20, -10),
    )
    branch = AiBranchingService.get_one_action_branch(
        gs=fixture.gs,
        action=move_action,
    )
    assert branch != None, "The action must be legal and performable"

    # Make sure that the branching makes double reactive fire severe
    moving_unit = branch.try_component(fixture.unit_move, CombatUnit)
    assert (
        moving_unit == None
    ), "Expects the moving unit to get double SUPPRESS, resulting in a kill."
