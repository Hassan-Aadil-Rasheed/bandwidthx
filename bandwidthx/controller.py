"""Bounded controller interface; current implementation changes no network state."""

from typing import Protocol

from .auction import Allocation


class NetworkController(Protocol):
    def apply(self, allocations: tuple[Allocation, ...]) -> None:
        """Apply validated rates for a lease."""

    def restore_baseline(self) -> None:
        """Restore baseline rates when a lease expires or the demo resets."""


class DryRunController:
    """Records the requested operation without running router commands."""

    def __init__(self) -> None:
        self.last_requested: tuple[Allocation, ...] = ()
        self.restore_count = 0

    def apply(self, allocations: tuple[Allocation, ...]) -> None:
        self.last_requested = allocations

    def restore_baseline(self) -> None:
        self.last_requested = ()
        self.restore_count += 1
