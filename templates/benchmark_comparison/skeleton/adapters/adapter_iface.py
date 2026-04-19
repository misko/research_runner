"""Adapter ABC for benchmark_comparison projects.

Every models/<name>/adapter.py must implement this Protocol.
Per project_format.md (benchmark_comparison) §2.
"""
from __future__ import annotations

from typing import Protocol


class ModelAdapter(Protocol):
    name: str

    def load(self) -> None:
        ...

    def predict(self, item: dict) -> dict:
        ...

    def cleanup(self) -> None:
        ...
