"""Measure an issued command from allowed observations, never select an action."""

import json
import math

from libagent import packet


def receipt(history, now):
    previous = history[-1]
    a = previous["action"]
    if a["tool"] == "rejected":
        return {"executed": False, "reason": a["reason"]}
    before = previous["robot"]
    target = a["target_mm"]
    moved = math.dist(before["eef_mm"], now["eef_mm"])
    remaining = math.dist(now["eef_mm"], target)
    gap_change = now["finger_gap_mm"] - before["finger_gap_mm"]
    matches = 0
    # Only count prior copies visible within the baseline's five-action window.
    for other in reversed(history[-5:]):
        if (other["action"]["tool"], other["action"].get("v")) != (a["tool"], a["v"]):
            break
        matches += 1
    return {
        "same_command_in_a_row_last5": matches,
        "eef_travel_mm": round(moved, 1),
        "remaining_mm": round(remaining, 1),
        "within_5mm_of_command": remaining <= 5,
        "gripper_command": "opening" if a["v"][-1] < 0 else "closing",
        "gap_change_mm": round(gap_change, 1),
        "little_change": moved < 2 and abs(gap_change) < 2,
    }


def feedback_packet(goal, history, now, mode, turn):
    # Baseline and treatment share the original baseline message sequence.
    parts = packet(goal, history, now, "base", turn)
    if history and mode == "orbit":
        report = receipt(history, now)
        parts.append(
            {
                "type": "text",
                "text": json.dumps({"motion_receipt": report}, separators=(",", ":")),
            }
        )
        parts.append(
            {
                "type": "text",
                "text": "Reaching a command is not evidence of grasp. Check actual motion and finger gap. If the last command made little change, choose a different command that advances the task. A zero translation can change the gripper alone.",
            }
        )
    return parts
