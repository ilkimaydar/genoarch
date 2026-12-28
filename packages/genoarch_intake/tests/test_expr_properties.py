"""Property tests of the expression language: an independent oracle for arithmetic and logic, round trips, and a fuzz for crashes."""
from genoarch_intake.expr import KEYWORDS, MACROS, Attr, Binary, Call, ExprError, ListLit, Lit, Macro, Name, Unary, evaluate, parse, unparse
from hypothesis import given, settings
from hypothesis import strategies as st

FAST = settings(max_examples=150, deadline=None)
ENV = {"a": 4, "b": -2, "xs": [1, 2, 3, 4], "flag": True, "none": None}

# ---- oracle: nested tuples evaluated by plain Python, rendered to fully parenthesised text ---------------------------------------
int_leaf = st.one_of(st.integers(min_value=0, max_value=50).map(lambda n: ("lit", n)), st.sampled_from([("var", "a"), ("var", "b")]))
int_tree = st.recursive(
    int_leaf, lambda kids: st.tuples(st.sampled_from(["+", "-"]), kids, kids).map(lambda t: ("bin", *t)) | kids.map(lambda k: ("neg", k)), max_leaves=8
)


def int_text(t):
    kind = t[0]
    if kind == "lit":
        return str(t[1])
    if kind == "var":
        return t[1]
    if kind == "neg":
        return f"(-{int_text(t[1])})"
    return f"({int_text(t[2])} {t[1]} {int_text(t[3])})"


def int_value(t):
    kind = t[0]
    if kind == "lit":
        return t[1]
    if kind == "var":
        return ENV[t[1]]
    if kind == "neg":
        return -int_value(t[1])
    return int_value(t[2]) + int_value(t[3]) if t[1] == "+" else int_value(t[2]) - int_value(t[3])


bool_tree = st.recursive(
    st.tuples(st.sampled_from(["==", "!=", "<", "<=", ">", ">="]), int_tree, int_tree).map(lambda t: ("cmp", *t)) | st.booleans().map(lambda v: ("bool", v)),
    lambda kids: st.tuples(st.sampled_from(["and", "or"]), kids, kids).map(lambda t: ("logic", *t)) | kids.map(lambda k: ("not", k)),
    max_leaves=6,
)


def bool_text(t):
    if t[0] == "bool":
        return "true" if t[1] else "false"
    if t[0] == "cmp":
        return f"({int_text(t[2])} {t[1]} {int_text(t[3])})"
    if t[0] == "not":
        return f"(not {bool_text(t[1])})"
    return f"({bool_text(t[2])} {t[1]} {bool_text(t[3])})"


def bool_value(t):
    if t[0] == "bool":
        return t[1]
    if t[0] == "cmp":
        left, right = int_value(t[2]), int_value(t[3])
        return {"==": left == right, "!=": left != right, "<": left < right, "<=": left <= right, ">": left > right, ">=": left >= right}[t[1]]
    if t[0] == "not":
        return not bool_value(t[1])
    return (bool_value(t[2]) and bool_value(t[3])) if t[1] == "and" else (bool_value(t[2]) or bool_value(t[3]))


@FAST
@given(int_tree)
def test_integer_arithmetic_matches_python(tree):
    assert evaluate(int_text(tree), ENV) == int_value(tree)


@FAST
@given(st.integers(0, 50), st.lists(st.tuples(st.sampled_from(["+", "-"]), st.integers(0, 50)), max_size=6))
def test_flat_sums_fold_from_the_left(first, rest):
    text = str(first) + "".join(f" {op} {n}" for op, n in rest)
    expected = first
    for op, n in rest:
        expected = expected + n if op == "+" else expected - n
    assert evaluate(text, {}) == expected


@FAST
@given(bool_tree)
def test_boolean_logic_matches_python(tree):
    assert evaluate(bool_text(tree), ENV) is bool_value(tree)


@FAST
@given(bool_tree, bool_tree)
def test_de_morgan_holds(left, right):
    a, b = bool_text(left), bool_text(right)
    assert evaluate(f"(not ({a} and {b}))", ENV) == evaluate(f"((not {a}) or (not {b}))", ENV)


@FAST
@given(st.lists(st.integers(-5, 5), max_size=12), st.integers(-5, 5))
def test_macros_match_list_comprehensions(values, pivot):
    env = {"xs": values, "p": pivot}
    assert evaluate("filter(xs, v, v > p)", env) == [v for v in values if v > pivot]
    assert evaluate("count(xs, v, v > p)", env) == sum(1 for v in values if v > pivot)
    assert evaluate("exists(xs, v, v > p)", env) is any(v > pivot for v in values)
    assert evaluate("all(xs, v, v > p)", env) is all(v > pivot for v in values)
    assert evaluate("map(xs, v, v - p)", env) == [v - pivot for v in values]
    assert evaluate("first(xs)", env) == (values[0] if values else None)
    assert evaluate("len(xs)", env) == len(values)


# ---- round trip -------------------------------------------------------------------------------------------------------------------
FUNCTION_NAMES = {"len", "any_in", "first", "values", "if"}
IDENT = st.from_regex(r"^[a-z][a-z0-9_]{0,8}$", fullmatch=True).filter(lambda s: s not in KEYWORDS and s not in MACROS and s not in FUNCTION_NAMES)
STRINGS = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=8)
leaf = st.one_of(
    st.integers(min_value=0, max_value=10**9).map(Lit), STRINGS.map(Lit), st.sampled_from([Lit(None), Lit(True), Lit(False)]), IDENT.map(Name),
)


def _extend(kids):
    return st.one_of(
        st.tuples(kids, IDENT).map(lambda t: Attr(*t)),
        st.lists(kids, max_size=3).map(lambda items: ListLit(tuple(items))),
        st.tuples(st.sampled_from(["and", "or", "==", "!=", "<", "<=", ">", ">=", "in", "not in", "+", "-"]), kids, kids).map(lambda t: Binary(*t)),
        kids.map(lambda k: Unary("not", k)),
        kids.map(lambda k: Unary("-", k)),
        st.tuples(kids).map(lambda t: Call("len", t)),
        st.tuples(kids, kids).map(lambda t: Call("any_in", t)),
        st.tuples(kids, kids, kids).map(lambda t: Call("if", t)),
        st.tuples(st.sampled_from(sorted(MACROS)), kids, IDENT, kids).map(lambda t: Macro(*t)),
    )


trees = st.recursive(leaf, _extend, max_leaves=10)


@FAST
@given(trees)
def test_unparse_then_parse_gives_the_same_tree(tree):
    assert parse(unparse(tree)) == tree


@FAST
@given(trees)
def test_unparse_is_idempotent(tree):
    text = unparse(tree)
    assert unparse(parse(text)) == text


# ---- fuzz: nothing but ExprError may escape ---------------------------------------------------------------------------------------------
PIECES = [
    "x", "xs", "d", "1", "0", "true", "null", '"s"', "(", ")", "[", "]", ",", ".", "+", "-", "==", "<", "in", "not", "and", "or", "len", "exists", "v", "k",
    "if", " ",
]


@FAST
@given(st.lists(st.sampled_from(PIECES), max_size=14).map(" ".join))
def test_random_token_soup_raises_only_expr_error(text):
    env = {"x": 1, "xs": [1, 2], "d": {"k": 1}, "v": 2}
    try:
        tree = parse(text)
    except ExprError:
        return
    try:
        evaluate(tree, env)
    except ExprError:
        pass


@FAST
@given(st.text(max_size=40))
def test_arbitrary_text_raises_only_expr_error(text):
    try:
        parse(text)
    except ExprError:
        pass
