"""Registry shared by the paired runner and its independent action audit."""

from collections.abc import Callable
from dataclasses import dataclass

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


def view_count(protocol, index):
    return protocol.views[min(index, len(protocol.views) - 1)]
