"""Property tests: every random graph either plans in a valid order or reports a real cycle (seeded loops always run; Hypothesis adds more)."""
import random

import pytest
from dag_helpers import add
from genoarch_dag import CycleError, StageRegistry, plan


def build(n, requires_idx, ext_count):
    """Stage s{i} produces art_i and requires art_j (j an index below n) or ext_k (k >= n maps to external artifacts)."""
    reg = StageRegistry()
    for i in range(n):
        req = []
        for j in requires_idx[i]:
            name = f"art_{j}" if j < n else f"ext_{j - n}"
            if name not in req:
                req.append(name)
        add(reg, f"s{i}", requires=req, produces=[f"art_{i}"])
    return reg


def closure(reg, targets, available):
    seen, stack = set(), list(targets)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        for art in reg.get(name).requires:
            producer = reg.producer_of(art)
            if art not in available and producer is not None:
                stack.append(producer)
    return seen


def has_cycle(reg, names, available):
    state = {}

    def visit(name):
        state[name] = 1
        for art in reg.get(name).requires:
            producer = reg.producer_of(art)
            if art in available or producer is None:
                continue
            if state.get(producer) == 1 or (producer not in state and visit(producer)):
                return True
        state[name] = 2
        return False

    return any(name not in state and visit(name) for name in sorted(names))


def check(reg, targets, available):
    """Plan, then verify the outcome against an independent oracle. Returns 'cycle' or 'plan'."""
    names = closure(reg, targets, available)
    try:
        result = plan(reg, targets, available)
    except CycleError as err:
        assert has_cycle(reg, names, available), "reported a cycle that the oracle cannot find"
        cycle = err.cycle
        assert cycle[0] == cycle[-1] and len(cycle) >= 2
        for a, b in zip(cycle, cycle[1:]):
            assert any(reg.producer_of(art) == b and art not in available for art in reg.get(a).requires), f"{a} does not depend on {b}"
        return "cycle"
    assert not has_cycle(reg, names, available), "planned a graph that has a cycle"
    position = {name: i for i, name in enumerate(result.order)}
    assert len(position) == len(result.order)
    runnable = set()
    for name in result.order:
        for art in reg.get(name).requires:
            if art in available:
                continue
            assert reg.producer_of(art) in position and position[reg.producer_of(art)] < position[name]
    changed = True
    while changed:
        changed = False
        for name in names - runnable:
            if all(art in available or (reg.producer_of(art) in runnable) for art in reg.get(name).requires):
                runnable.add(name)
                changed = True
    assert set(result.order) == runnable
    assert {s.stage for s in result.skipped} == names - runnable
    assert set(result.targets) == set(targets)
    return "plan"


def random_case(rng, allow_cycles):
    n = rng.randint(1, 9)
    ext = rng.randint(0, 3)
    requires = []
    for i in range(n):
        pool = [j for j in range(n + ext) if (allow_cycles or j < i or j >= n)]
        requires.append(rng.sample(pool, rng.randint(0, min(3, len(pool)))))
    reg = build(n, requires, ext)
    targets = rng.sample([f"s{i}" for i in range(n)], rng.randint(1, n))
    available = {f"ext_{k}" for k in range(ext) if rng.random() < 0.5}
    return reg, targets, available


def test_random_acyclic_graphs_always_plan_in_a_valid_order():
    rng = random.Random(20261223)
    outcomes = {check(*random_case(rng, allow_cycles=False)) for _ in range(300)}
    assert outcomes == {"plan"}


def test_random_graphs_with_possible_cycles_plan_or_name_a_real_cycle():
    rng = random.Random(7)
    outcomes = [check(*random_case(rng, allow_cycles=True)) for _ in range(600)]
    assert "cycle" in outcomes and "plan" in outcomes


def test_registration_order_never_changes_the_plan():
    rng = random.Random(99)
    for _ in range(60):
        reg, targets, available = random_case(rng, allow_cycles=False)
        shuffled = StageRegistry()
        specs = list(reg)
        rng.shuffle(specs)
        for spec in specs:
            shuffled.register(spec)
        assert plan(reg, targets, available).to_dict() == plan(shuffled, targets, available).to_dict()


def test_hypothesis_graphs_plan_or_name_a_real_cycle():
    hyp = pytest.importorskip("hypothesis")
    st = pytest.importorskip("hypothesis.strategies")

    @hyp.given(st.data())
    def run(data):
        n = data.draw(st.integers(1, 7))
        ext = data.draw(st.integers(0, 2))
        requires = [data.draw(st.lists(st.integers(0, n + ext - 1), max_size=3, unique=True)) for _ in range(n)]
        targets = data.draw(st.lists(st.sampled_from([f"s{i}" for i in range(n)]), min_size=1, max_size=n, unique=True))
        available = {f"ext_{k}" for k in data.draw(st.lists(st.integers(0, max(ext - 1, 0)), max_size=ext, unique=True))} if ext else set()
        check(build(n, requires, ext), targets, available)

    run()
