"""N-Queens Visualizer: watch backtracking search solve the N-Queens puzzle."""

from .solver import Action, Step, count_solutions, is_valid_solution, solutions, solve_steps

__all__ = ["Action", "Step", "count_solutions", "is_valid_solution", "solutions", "solve_steps"]
__version__ = "1.0.0"
