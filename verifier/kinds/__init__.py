from . import decomposition, equality, inequality, inequality_solution, optimum, solution_set, witness

_KINDS = {
    "equality": equality,
    "solution_set": solution_set,
    "inequality_solution": inequality_solution,
    "optimum": optimum,
    "inequality": inequality,
    "witness": witness,
    "decomposition": decomposition,
}


def get_kind(name):
    return _KINDS.get(name)


def implemented_kinds() -> tuple[str, ...]:
    return tuple(_KINDS)
