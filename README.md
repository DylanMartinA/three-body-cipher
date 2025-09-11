# Three-Body Chaos Encryption

This is a rebuild of a project I worked on between September 2025 and January 2026,
after I lost access to the original repository. Commit dates follow a reconstructed
timeline of that work.

A computational physics and cryptography experiment. The plan is to simulate the gravitational
three-body problem with [REBOUND](https://rebound.readthedocs.io/), turn the chaotic trajectories
into a deterministic byte stream, use that stream as the keystream for an experimental XOR cipher,
and then evaluate its statistics, reproducibility and weaknesses. It is a study of the idea, not a
cipher to rely on.

## Install

Requires [uv](https://docs.astral.sh/uv/).

    uv sync

## Tests

    uv run pytest
