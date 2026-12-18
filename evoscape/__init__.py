"""evoscape: an artificial-life ecosystem with evolving creature genomes."""

from .creatures import Creature, Genome, Physiology, TRAITS
from .sim import Simulation, SCENARIOS, make_scenario
from .stats import Stats
from .world import FoodGrid

__version__ = "0.1.0"

__all__ = ["Creature", "Genome", "Physiology", "TRAITS", "Simulation", "SCENARIOS",
           "make_scenario", "Stats", "FoodGrid"]
