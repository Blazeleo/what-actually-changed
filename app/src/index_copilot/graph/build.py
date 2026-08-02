"""Graph definition: watcher -> applicability_screen -> impact_mapper ->
memo_drafter -> [interrupt: analyst sign-off].

Four nodes, deliberately not more (see docs/design/brief.md, Architecture). The
checkpointer below is the Phase 6 memory story - state survives the
interrupt without a separate memory system bolted on top.

Phase 7 (adaptive behavior) lands here too: once the analyst's decision
comes back from the interrupt, it's appended to the feedback log
(tools/feedback_log.py) before the graph ends - see that module's docstring
for exactly what this does and, more importantly, doesn't do.
"""

from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import interrupt

from index_copilot.graph.state import GraphState
from index_copilot.nodes.applicability_screen import applicability_screen
from index_copilot.nodes.impact_mapper import impact_mapper
from index_copilot.nodes.memo_drafter import memo_drafter
from index_copilot.nodes.watcher import watcher
from index_copilot.tools.feedback_log import record_decision


def analyst_signoff(state: GraphState) -> GraphState:
    decision = interrupt(
        {
            "memo": state.get("memo"),
            "prompt": "Approve this drafted memo as actionable? (approved/rejected)",
        }
    )

    applicability = state.get("applicability_result") or {}
    memo = state.get("memo") or {}
    record_decision(
        document_text=state.get("document_text", ""),
        applicability_reasoning=applicability.get("reasoning", ""),
        matched_funds=applicability.get("matched_funds", []),
        memo_summary=memo.get("summary", ""),
        decision=decision,
    )

    return {**state, "analyst_decision": decision}


def build_graph():
    graph = StateGraph(GraphState)

    graph.add_node("watcher", watcher)
    graph.add_node("applicability_screen", applicability_screen)
    graph.add_node("impact_mapper", impact_mapper)
    graph.add_node("memo_drafter", memo_drafter)
    graph.add_node("analyst_signoff", analyst_signoff)

    graph.set_entry_point("watcher")
    graph.add_edge("watcher", "applicability_screen")
    graph.add_edge("applicability_screen", "impact_mapper")
    graph.add_edge("impact_mapper", "memo_drafter")
    graph.add_edge("memo_drafter", "analyst_signoff")
    graph.add_edge("analyst_signoff", END)

    return graph.compile(checkpointer=MemorySaver())
