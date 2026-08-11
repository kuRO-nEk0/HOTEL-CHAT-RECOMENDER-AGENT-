"""
Tools, using the Unit 1 abstractions directly.

The Tool class and @tool decorator below are the ones from the course notes,
unchanged in shape. The point of this file is that the vocabulary you can
defend in a review — Tool, Thought, Action, Observation — is the vocabulary
actually in the code, not a layer of jargon painted over it afterwards.

The loop that consumes these lives in loop.py.
"""

from __future__ import annotations

import inspect
import json
from typing import Callable


# ----------------------------------------------------------------------
# Unit 1: the Tool abstraction
# ----------------------------------------------------------------------

class Tool:
    """A callable plus enough description for an LLM to know when to use it.

    name        what the model writes in its Action
    description what the function does, in one line
    func        the thing that actually runs
    arguments   (name, type) pairs
    outputs     return type
    """

    def __init__(self, name: str, description: str, func: Callable,
                 arguments: list, outputs: str):
        self.name = name
        self.description = description
        self.func = func
        self.arguments = arguments
        self.outputs = outputs

    def to_string(self) -> str:
        args_str = ", ".join(f"{n}: {t}" for n, t in self.arguments)
        return (f"Tool Name: {self.name},"
                f" Description: {self.description},"
                f" Arguments: {args_str},"
                f" Outputs: {self.outputs}")

    def __call__(self, *args, **kwargs):
        return self.func(*args, **kwargs)


def tool(func: Callable) -> Tool:
    """Build a Tool from a function's signature and docstring.

    Requires type hints and a docstring — the LLM only ever sees those, never
    the implementation. How the tool works is irrelevant to the model; what it
    is called, what it takes and what it returns is everything.
    """
    signature = inspect.signature(func)
    arguments = [
        (p.name, getattr(p.annotation, "__name__", str(p.annotation)))
        for p in signature.parameters.values()
    ]
    ret = signature.return_annotation
    outputs = ("No return annotation" if ret is inspect._empty
               else getattr(ret, "__name__", str(ret)))
    return Tool(
        name=func.__name__,
        description=(func.__doc__ or "No description provided.").strip().split("\n")[0],
        func=func,
        arguments=arguments,
        outputs=outputs,
    )


# ----------------------------------------------------------------------
# The Body: what this agent is equipped to do
#
# Three tools, deliberately. An agent with twenty tools picks the wrong one;
# an agent with three does not have room to be confused. All three are
# read-only — the agent cannot book, so it cannot mis-book.
# ----------------------------------------------------------------------

@tool
def search_properties(city: str, budget_max_inr: int, vibe: str,
                      guests: int) -> list:
    """Find stays in a city matching a budget, party size and desired feel."""
    from ..retrieval import search
    return [r.as_dict() for r in
            search(city=city, budget_max_inr=budget_max_inr,
                   vibe=vibe, guests=guests)]


@tool
def get_property_details(property_id: str) -> dict:
    """Fetch the full record for one property the guest asked about."""
    from ..retrieval import details
    return details(property_id)


@tool
def count_matches(city: str, budget_max_inr: int) -> int:
    """Count properties in a city under a price, without fetching them."""
    from ..retrieval import count
    return count(city=city, budget_max_inr=budget_max_inr)


TOOLS = [search_properties, get_property_details, count_matches]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def tools_description() -> str:
    """The block injected into the system prompt.

    This is the whole of "giving tools to an LLM" — a text description of each
    one. There is no other channel; the model never sees the implementation.
    """
    return "\n".join(t.to_string() for t in TOOLS)


if __name__ == "__main__":
    print(tools_description())
