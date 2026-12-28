"""R15 pin for the planner (IMP102): a rule that a mutation flip showed the existing suite does not hold. Every stage is SYNTHETIC (invented names, no
real data, no network)."""
from dag_helpers import add
from genoarch_dag import StageRegistry, plan


def test_the_edges_of_a_stage_are_sorted_by_artifact_name_whatever_order_it_lists_its_requirements():
    """Plan.edges holds each runnable stage's inputs sorted by artifact name, so the plan, and the run record built from it, do not depend on the order in
    which a stage lists its requirements. Source: planner.py (the sort); its docstring promises a deterministic order but names only the stage order, so
    this pins the current behaviour. No old test asserted the edge order of a stage whose requirements are declared out of name order (unsorted edges
    stayed green)."""
    reg = StageRegistry()
    add(reg, "mk", requires=["alpha_in"], produces=["mid"])
    add(reg, "joiner", requires=["zeta_in", "mid", "alpha_in"], produces=["joined"])
    result = plan(reg, ["joiner"], ["alpha_in", "zeta_in"])
    assert [(e.artifact, e.producer) for e in result.edges["joiner"]] == [("alpha_in", None), ("mid", "mk"), ("zeta_in", None)]
    assert [e["artifact"] for e in result.to_dict()["edges"]["joiner"]] == ["alpha_in", "mid", "zeta_in"]
