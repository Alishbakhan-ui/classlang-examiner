"""
phase.py - the common shape of every compiler phase.

All six phases (tokenizer, syntax analyzer, semantic analyzer,
intermediate code, optimizer, target code) inherit from Phase.
Each one takes the output of the phase before it and returns its own output:

    source text -> tokens -> syntax tree -> checked tree -> ... -> Python code
"""

from abc import ABC, abstractmethod   # ABC = Abstract Base Class


class Phase(ABC):
    """Base class for a compiler phase. It cannot be used on its own."""

    name = "Phase"   # each phase sets its own name, used in error messages

    def __init__(self, errors):
        # The ErrorHandler shared by all phases.
        self.errors = errors

    @abstractmethod
    def run(self, data):
        """Take the previous phase's output and return this phase's output.
        Every phase must write its own version of this method."""
        pass
