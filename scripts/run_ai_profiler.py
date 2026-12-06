import random

from common.scene_utils import SceneUtils
from flanker_ai.ai_system import AiSystem
from flanker_core.systems.action_system import ActionSystem

if __name__ == "__main__":
    gs = SceneUtils.get_game_state(
        scene_names=[
            "experiment-settings",
            "scene-v2-1",
            "blue-grid-33-los-filter-r1",
            "red-rh",
        ]
    )

    # Ensures that each run is consistent in search size
    random.seed(10)

    def run_perf_test() -> None:
        # result = AiMatch.run_match(gs)
        # if result.winner == None:
        #     print(f"No winner; draw")
        # else:
        #     print(f"Winner is {result.winner}")
        initiative = ActionSystem.get_initiative(gs)
        action_result = AiSystem.perform_action(gs, faction=initiative)
        if action_result != None:
            if action_result.policy_log != None:
                print(action_result.policy_log.tree_size)

    from timeit import timeit

    exec_time = timeit(run_perf_test, number=1)
    print(f"Execution time: {exec_time:.6f} seconds")

    # import cProfile
    # import pstats

    # prof_file = "./scripts/outputs/ai-perftest.prof"
    # cProfile.run("run_perf_test()", sort="cumtime", filename=prof_file)
    # p = pstats.Stats(prof_file)
    # p.strip_dirs()
    # p.sort_stats("cumtime")
    # p.print_stats(20)
