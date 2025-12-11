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

## Notebooks

The notebooks in `notebooks/` call into the `threebody` package. `uv sync` installs JupyterLab
with the dev dependencies, so start it from the project environment:

    uv run jupyter lab

- `presets.ipynb` runs the figure-eight orbit and the Pythagorean problem, with their
  trajectories and energy error.
- `chaos.ipynb` compares nearby runs of both presets, with their separation, Lyapunov estimates,
  close encounters and the Pythagorean escape.
- `keystream.ipynb` shows raw and hashed keystream output side by side, as bit images and byte
  histograms, and what a one bit change in the seed does to each.
- `cipher.ipynb` encrypts a sample message with a fixed demo seed and nonce, with the orbit they
  derive and the ciphertext as hex, then decrypts it and shows what a wrong key gives.

Notebooks are committed with outputs cleared, and the tests check this. Clear them before
committing:

    uv run jupyter nbconvert --clear-output --inplace notebooks/*.ipynb
