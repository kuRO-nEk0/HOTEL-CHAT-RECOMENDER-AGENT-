"""Interactive demo.

    python -m hotel_recsys.cli            # LLM router if a key is present
    python -m hotel_recsys.cli --offline  # keyword router, no network at all

Offline mode is a first-class feature, not a workaround. A live demo must not
depend on a free-tier quota that may have rate-limited five minutes earlier.
Retrieval and ranking are identical in both modes — only understanding and
wording degrade.

Every turn prints its Thought, Action and Observation. That transcript is the
demo: a polished UI over an agent nobody can inspect is worse than a terminal
that shows its reasoning.
"""

from __future__ import annotations

import argparse

from .agent import compose, loop, policy, router
from .models import Branch, Slots
from .retrieval import embeddings


def handle_turn(message: str, slots: Slots, history: list[dict],
                prefer_llm: bool) -> tuple[str, Slots]:
    intent, slots, backend = router.route(message, slots, history, prefer_llm=prefer_llm)
    branch, reason = policy.decide_branch(intent, slots,
                                          just_rejected=bool(slots.rejected_ids))

    print(f"\n  THOUGHT     intent={intent.value}  branch={branch.value}  "
          f"({reason})  [router: {backend}]")

    if branch is Branch.RECOMMEND:
        run = loop.recommend(slots)
        print(f"  ACTION      search_properties({run.final_kwargs})")
        print(f"  OBSERVATION {len(run.results)} candidates"
              + (f", relaxed: {run.relaxations}" if run.relaxations else ""))
        return compose.compose_recommendation(run.results, run.relaxations, message), slots

    print("  ACTION      none")
    if branch is Branch.ASK_ONE:
        return compose.compose_clarifying_question(policy.next_question(slots), slots), slots
    if branch is Branch.OUT_OF_SCOPE:
        return compose.compose_decline(), slots
    return compose.compose_conversational(message, slots), slots


def main() -> None:
    parser = argparse.ArgumentParser(description="Assam travel assistant demo")
    parser.add_argument("--offline", action="store_true",
                        help="keyword router only, no API calls")
    args = parser.parse_args()

    prefer_llm = not args.offline
    print(f"[demo] embedding backend: {embeddings.backend_name()}")
    print(f"[demo] {'live mode (LLM router if key present)' if prefer_llm else 'offline mode'}")
    print("\nTravel assistant for Assam. Ctrl-C to quit.\n")

    slots = Slots()
    history: list[dict] = []

    while True:
        try:
            message = input("you > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            return
        if not message:
            continue

        reply, slots = handle_turn(message, slots, history, prefer_llm)
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": reply})
        print(f"\nbot > {reply}\n")


if __name__ == "__main__":
    main()
