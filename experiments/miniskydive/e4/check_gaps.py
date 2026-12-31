"""The energy detector consumes samples, not timestamp gaps."""

import pytest
from skydive_agent.audio.vad import EnergyVAD
from skydive_agent.config import VADConfig


@pytest.mark.parametrize(
    "pattern, expected",
    [
        ("00", []),
        ("11", [(2, "speech_start")]),
        ("101", []),
        ("1-1", [(3, "speech_start")]),
        ("1111110000000000", [(2, "speech_start"), (10, "speech_end")]),
    ],
)
def test_energy_vad_gaps(pattern, expected):
    detector = EnergyVAD(
        VADConfig(
            backend="energy",
            sample_rate=16000,
            start_ms=60,
            hangover_ms=150,
            speech_dbfs=-30,
            streaming_partial=False,
        )
    )
    observed = []
    for i, symbol in enumerate(pattern, 1):
        if symbol == "-":
            continue
        pcm = (12000 * int(symbol)).to_bytes(2, "little", signed=True) * 640
        observed.extend(
            (i, e.kind)
            for e in detector.feed(pcm)
            if e.kind in ("speech_start", "speech_end")
        )
    assert observed == expected
