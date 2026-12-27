"""Registry shared by the paired runner and its independent action audit."""

from collections.abc import Callable
from dataclasses import dataclass, replace

import feedback
import grounded
import reference
import separate
from libagent import infer, packet, parse, system


def decode(raw, history):
    return parse(raw)


@dataclass(frozen=True)
class Protocol:
    initial: int
    build: Callable
    query: Callable
    decode: Callable
    instruction: str
    modules: tuple
    views: tuple
    suite: str = "libero_spatial"
    tasks: tuple = (2, 5)


BASE = Protocol(0, packet, infer, decode, system, (), (2, 4))
PROTOCOLS = {
    "receipts": Protocol(
        10, feedback.feedback_packet, infer, decode, system, ("feedback",), (2, 4)
    ),
    "reference": Protocol(
        13,
        reference.inputs,
        reference.query,
        reference.decode,
        reference.INSTRUCTION,
        ("reference",),
        (1, 2),
    ),
    "separate": Protocol(
        14,
        separate.build,
        separate.query,
        separate.decode,
        separate.INSTRUCTION,
        ("reference", "separate"),
        (1, 2),
    ),
    "grounded": Protocol(
        15,
        grounded.inputs,
        grounded.query,
        grounded.decode,
        grounded.INSTRUCTION,
        ("reference", "separate", "grounded", "spatial", "candidates"),
        (2, 1, 2),
    ),
}


# Same perception and controller as grounded; different upstream suite and states.
PROTOCOLS["goal"] = replace(
    PROTOCOLS["grounded"], suite="libero_goal", tasks=(5, 8), initial=0
)


def episode(suite, task, index, mode):
    prefix = {"libero_spatial": "s", "libero_goal": "g"}[suite]
    return f"{prefix}{task + 1:02}-i{index:02}-{mode}"


def view_count(protocol, index):
    return protocol.views[min(index, len(protocol.views) - 1)]
