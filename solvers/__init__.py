"""Solver registry. Every solver module exposes

    solve(puzzle, *, timeout=60.0, on_step=None, **options) -> core.result.SolveResult

Person 2: add solvers/z3_solver.py and solvers/sa.py with that signature;
they are already registered here.
"""
from importlib import import_module

_MODULES = {
    "dfs": "solvers.dfs",
    "csp": "solvers.csp",
    "z3": "solvers.z3_solver",
    "sa": "solvers.sa",
}


def get_solver(name: str):
    if name not in _MODULES:
        raise KeyError(f"unknown solver {name!r}; choose from {sorted(_MODULES)}")
    return import_module(_MODULES[name]).solve


def solver_names() -> list:
    return list(_MODULES)
