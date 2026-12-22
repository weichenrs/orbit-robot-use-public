"""ORBIT 05.1: inert event-contract replay; no robot or model imports."""
from __future__ import annotations

from copy import deepcopy
import math

SCHEMA_VERSION = 1
EXECUTION = {"rejected", "running", "completed", "aborted", "unknown"}
EFFECT = {"satisfied", "violated", "unknown"}
COMMON = {"kind", "event_id", "episode", "generation", "wall_ms", "tick"}
FIELDS = {
    "observation": {"observation_id", "target", "active", "valid_until_ms", "budget"},
    "proposal": {"observation_id", "target", "action_id", "skill", "parent_action_id"},
    "dispatch": {"observation_id", "target", "action_id"},
    "receipt": {"observation_id", "target", "action_id", "execution", "effect", "evidence", "reason"},
    "verdict": {"observation_id", "target", "action_id", "effect", "evidence", "reason", "allowed_next"},
}
EVIDENCE_FIELDS = {"kind", "source", "tick", "wall_ms", "valid_until_ms", "value"}


def _number(value):
    return (type(value) is int and value >= 0) or (type(value) is float and math.isfinite(value) and value >= 0)


def _integer(value):
    return type(value) is int and value >= 0


def _id(value):
    return isinstance(value, str) and bool(value.strip())


def _evidence_valid(evidence, wall_ms, tick):
    """Validate temporal provenance, not semantic sufficiency (05.2)."""
    if not isinstance(evidence, list) or not evidence:
        return False
    measured = False
    for e in evidence:
        if not isinstance(e, dict) or set(e) != EVIDENCE_FIELDS:
            return False
        if not _id(e["kind"]) or e["source"] not in ("measured", "inferred"):
            return False
        if not _integer(e["tick"]) or e["tick"] > tick:
            return False
        if not _number(e["wall_ms"]) or not _number(e["valid_until_ms"]):
            return False
        if not e["wall_ms"] <= wall_ms < e["valid_until_ms"]:
            return False
        value = e["value"]
        if value is None or not (
            type(value) is bool or isinstance(value, str)
            or type(value) is int or (type(value) is float and math.isfinite(value))
        ):
            return False
        measured |= e["source"] == "measured"
    return measured


def replay(events):
    """Read one episode's ordered events. Accepted dispatches are historical only.

    Grade records are returned separately and never influence decisions/state.
    Invalid or stale events are logged and never trigger a new action. A newer
    observation generation invalidates previous actions and proposals.
    """
    episode = None
    generation = -1
    current = None
    active = False
    last_wall = -1
    last_tick = -1
    actions = {}
    last_action = None
    seen_events = set()
    seen_observations = set()
    seen_actions = set()
    decisions = []
    grades = []

    def reject(e, reason):
        decisions.append({"event_id": e.get("event_id"), "accepted": False, "reason": reason})

    def accept(e, reason):
        decisions.append({"event_id": e["event_id"], "accepted": True, "reason": reason})

    def gate(p, now, tick):
        if not active or current is None:
            return "inactive"
        if p["observation_id"] != current["observation_id"] or p["target"] != current["target"]:
            return "stale_observation_or_target"
        if now >= current["valid_until_ms"]:
            return "expired_observation"
        budget = current.get("budget", {})
        if budget.get("remaining_actions") == 0:
            return "budget_exhausted"
        parent = p.get("parent_action_id")
        if last_action is None:
            return None if parent is None else "unexpected_parent"
        if parent != last_action:
            return "parent_mismatch"
        a = actions[last_action]
        verdict = a.get("verdict")
        if a.get("execution") != "completed" or not verdict or verdict["effect"] != "satisfied":
            return "parent_not_verified"
        if verdict["observation_id"] != current["observation_id"]:
            return "stale_verdict"
        if p["skill"] not in verdict.get("allowed_next", []):
            return "skill_not_allowed"
        if not _evidence_valid(verdict.get("evidence"), now, tick):
            return "expired_or_unknown_evidence"
        return None

    for raw in events:
        if not isinstance(raw, dict):
            reject({}, "invalid_event")
            continue
        e = deepcopy(raw)
        kind = e.get("kind")
        # Grade is a separate stream, deliberately without clock or ID side effects.
        if kind == "grade":
            grades.append(e)
            continue
        if not isinstance(kind, str) or kind not in FIELDS or set(e) - COMMON - FIELDS[kind]:
            reject(e, "unsupported_event_or_field")
            continue
        if not (
            COMMON <= set(e) and _id(e["event_id"]) and _id(e["episode"])
            and _integer(e["generation"]) and _number(e["wall_ms"]) and _integer(e["tick"])
        ):
            reject(e, "invalid_envelope")
            continue
        if episode is not None and e["episode"] != episode:
            reject(e, "different_episode")
            continue
        if e["event_id"] in seen_events:
            reject(e, "duplicate_event")
            continue
        seen_events.add(e["event_id"])
        episode = e["episode"]
        if e["generation"] < generation:
            reject(e, "old_generation")
            continue
        if e["generation"] > generation and kind != "observation":
            reject(e, "generation_requires_observation")
            continue
        if e["wall_ms"] < last_wall or (e["generation"] == generation and e["tick"] < last_tick):
            reject(e, "nonmonotonic_clock")
            continue
        # Preserve explicit log time even when a contextual event is refused.
        last_wall, last_tick = e["wall_ms"], e["tick"]

        if kind == "observation":
            budget = e.get("budget", {})
            if not (
                _id(e.get("observation_id")) and type(e.get("active")) is bool
                and (not e["active"] or _id(e.get("target")))
                and _number(e.get("valid_until_ms"))
                and e["wall_ms"] < e["valid_until_ms"]
                and isinstance(budget, dict) and all(isinstance(k, str) and _integer(v) for k, v in budget.items())
            ):
                active = False
                reject(e, "invalid_observation")
                continue
            if e["observation_id"] in seen_observations:
                reject(e, "duplicate_observation")
                continue
            seen_observations.add(e["observation_id"])
            if e["generation"] > generation:
                generation = e["generation"]
                current = None
                actions = {}
                last_action = None
                active = True
            # Cancellation or target change requires a new generation to resume.
            if not active or not e["active"] or (current is not None and e.get("target") != current.get("target")):
                active = False
                current = None
                reject(e, "cancelled_or_target_changed")
                continue
            current = {k: e[k] for k in ("observation_id", "target", "valid_until_ms")}
            current["budget"] = deepcopy(budget)
            accept(e, "observation_recorded")
            continue

        if not active or current is None:
            reject(e, "inactive")
            continue
        if not (
            _id(e.get("action_id")) and _id(e.get("observation_id"))
            and _id(e.get("target")) and e["target"] == current["target"]
        ):
            reject(e, "invalid_action_or_target")
            continue
        aid = e["action_id"]
        if kind == "proposal":
            if not _id(e.get("skill")) or (e.get("parent_action_id") is not None and not _id(e["parent_action_id"])):
                reject(e, "invalid_proposal")
                continue
            if aid in seen_actions:
                reject(e, "duplicate_action")
                continue
            seen_actions.add(aid)
            reason = gate(e, e["wall_ms"], e["tick"])
            if reason:
                reject(e, reason)
                continue
            actions[aid] = {"proposal": deepcopy(e), "dispatched": False}
            accept(e, "proposal_recorded")
            continue

        a = actions.get(aid)
        if a is None:
            reject(e, "unknown_action")
            continue
        p = a["proposal"]
        if kind == "dispatch":
            if a["dispatched"] or e["observation_id"] != p["observation_id"]:
                reject(e, "duplicate_or_mismatched_dispatch")
                continue
            reason = gate(p, e["wall_ms"], e["tick"])
            if reason:
                reject(e, reason)
                continue
            a["dispatched"] = True
            a["execution"] = "running"
            last_action = aid
            if "remaining_actions" in current["budget"]:
                current["budget"]["remaining_actions"] -= 1
            accept(e, "historical_dispatch_recorded")
            continue

        if not a["dispatched"] or aid != last_action:
            reject(e, "not_current_dispatched_action")
            continue
        if kind == "receipt":
            if e["observation_id"] != p["observation_id"]:
                reject(e, "receipt_observation_mismatch")
                continue
            if not isinstance(e.get("execution"), str) or e["execution"] not in EXECUTION:
                reject(e, "invalid_execution")
                continue
            if not isinstance(e.get("effect", "unknown"), str) or e.get("effect", "unknown") not in EFFECT:
                reject(e, "invalid_effect")
                continue
            if a["execution"] != "running":
                # A conflicting terminal receipt invalidates the previous verdict.
                if e["execution"] != a["execution"]:
                    a.pop("verdict", None)
                reject(e, "duplicate_or_conflicting_receipt")
                continue
            a["execution"] = e["execution"]
            a["receipt"] = {k: deepcopy(e[k]) for k in ("execution", "effect", "evidence", "reason") if k in e}
            # A receipt claim alone is not authorization of the next action.
            accept(e, "receipt_recorded")
            continue

        if kind == "verdict":
            if e["observation_id"] != current["observation_id"]:
                reject(e, "stale_verdict")
                continue
            if not isinstance(e.get("effect"), str) or e["effect"] not in EFFECT:
                a.pop("verdict", None)
                reject(e, "invalid_effect")
                continue
            allowed = e.get("allowed_next", [])
            if not isinstance(allowed, list) or not all(_id(v) for v in allowed):
                a.pop("verdict", None)
                reject(e, "invalid_allowed_next")
                continue
            if e["effect"] == "satisfied" and (
                a["execution"] != "completed" or not _evidence_valid(e.get("evidence"), e["wall_ms"], e["tick"])
            ):
                a.pop("verdict", None)
                reject(e, "unverified_effect")
                continue
            a["verdict"] = deepcopy(e)
            accept(e, "verdict_recorded")

    return {
        "schema_version": SCHEMA_VERSION,
        "decisions": decisions,
        "state": {"episode": episode, "generation": generation, "active": active,
                  "observation": current, "last_action": last_action, "actions": actions},
        "grades": grades,
        "actions_emitted": 0,
    }


def normalize_legacy(audit, episode):
    """Conservatively inventory old trial audit fields; never infer action IDs.

    Original audit does not encode the new contract's generation or correlation
    IDs. Its note and timestamps are historical facts, not actionable events.
    The entire legacy result/hold are evaluation-only and kept out of observations.
    """
    records = []
    for e in audit.get("events", []):
        if not isinstance(e, dict):
            continue
        records.append({
            "episode": episode,
            "legacy_event_id": e.get("id"),
            "simulation_seconds": e.get("t"),
            "monotonic_seconds": e.get("wall"),
            "note": e.get("note"),
            "generation": None,
            "tick": None,
            "observation_id": None,
            "action_id": None,
            "target": None,
            "execution": "unknown",
            "effect": "unknown",
            "actionable": False,
        })
    return {"schema_version": SCHEMA_VERSION, "legacy_records": records,
            "grades": {"result": deepcopy(audit.get("result")), "hold": deepcopy(audit.get("hold"))},
            "actions_emitted": 0}
