"""Tool surface for the researcher agent. Currently: a mock knowledge-base
search tool with canned results so the demo is reproducible."""

from .search import KbDocument, MockSearchTool

__all__ = ["KbDocument", "MockSearchTool"]
