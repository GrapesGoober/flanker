from common.scene_utils import SceneUtils
from flanker_core.models import components
from flanker_core.models.components import InitiativeState
from flanker_core.systems.los_system import LosSystem

if __name__ == "__main__":
    gs = SceneUtils.get_game_state(["demo"])

    def calculate_visibility() -> None:

        for _, unit, transform in gs.query(
            components.CombatUnit,
            components.Transform,
        ):
            if unit.faction == InitiativeState.Faction.RED:
                continue

            LosSystem.get_los_polygon(gs, transform.position)

    from timeit import timeit

    exec_time = timeit(calculate_visibility, number=1)
    print(f"Execution time: {exec_time:.6f} seconds")

    # import cProfile
    # import pstats

    # cProfile.run("calculate_visibility()", sort="tottime", filename="perftest.prof")
    # p = pstats.Stats("./scripts/outputs/perftest.prof")
    # p.sort_stats("tottime")
    # p.print_stats(20)
