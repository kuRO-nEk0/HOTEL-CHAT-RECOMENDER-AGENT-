"""The agent loop — Thought, Action, Observation, until the objective is met.

This is what makes the system an agent rather than a pipeline. The loop exists
for one concrete reason: a search returning nothing is not a dead end, it is an
Observation the agent should react to by relaxing a constraint and retrying.

MAX_AGENT_STEPS caps it. A runaway loop is a runaway bill, and on a free tier
it is a burned daily quota.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .. import config
from ..models import SearchResult, Slots
from ..retrieval import search
from . import policy


@dataclass
class AgentRun:
    """The transcript as well as the answer.

    The transcript is what a reviewer needs to see; debugging a bad
    recommendation without it means guessing.
    """
    results: list[SearchResult] = field(default_factory=list)
    relaxations: list[str] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
    final_kwargs: dict = field(default_factory=dict)


def recommend(slots: Slots) -> AgentRun:
    """Search, relaxing one constraint per step until something is found."""
    run = AgentRun()
    kwargs = slots.to_search_kwargs()

    for step in range(config.MAX_AGENT_STEPS):
        run.steps.append({"step": step, "type": "action",
                          "tool": "search_properties", "input": dict(kwargs)})
        results = search(**kwargs)
        run.steps.append({"step": step, "type": "observation",
                          "candidates": len(results)})

        if results:
            run.results = results
            run.final_kwargs = kwargs
            return run

        kwargs, note = policy.relax(kwargs)
        if note is None:
            break                      # nothing left to give up; stop honestly
        run.relaxations.append(note)

    run.final_kwargs = kwargs
    return run
