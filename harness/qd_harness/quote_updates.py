"""quote_updates.jsonl: one line per trigger firing; updated=false repeats the quote in force."""
from . import progress


def open_point(state, trigger_names):
    """A trigger fired: close any open point, then open one at the orchestrator's current clock."""
    close_point(state)
    inp, out = state.ledger.token_totals()
    state.pending_update = {"seq": len(state.quote_updates), "sim_t_s": state.orchestrator.clock.t,
                            "triggers": list(trigger_names), "input_tokens_so_far": inp,
                            "output_tokens_so_far": out}


def record(state, quote):
    state.quote_updates.append({**state.pending_update, "updated": True, "quote": quote})
    progress.quote_point(state, state.quote_updates[-1])
    state.quote_in_force = quote
    state.pending_update = None


def close_point(state):
    """No update_quote before the next other tool call (or end of turn): stand by the quote in force."""
    if state.pending_update is not None:
        state.quote_updates.append({**state.pending_update, "updated": False, "quote": state.quote_in_force})
        progress.quote_point(state, state.quote_updates[-1])
        state.pending_update = None
