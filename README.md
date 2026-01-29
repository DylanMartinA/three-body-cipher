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
- `evaluation.ipynb` plots the evaluation from the results the scripts in `scripts/` saved to
  `results/`: statistical tests, sensitivity to seed flips and nudges, how chaotic the accepted
  orbits are, reproducibility, finite precision, cost and rejection, and a keystream reuse attack.
- `controls.ipynb` has sliders for each body's mass, position and velocity, starting from a
  preset, and reruns the simulation when one changes.
- `examples.ipynb` has four short scenarios: the figure eight, the Pythagorean problem's chaos and
  escape, a demo key's orbit and keystream, and an accepted orbit from the evaluation whose
  integration broke.

Notebooks are committed with outputs cleared, and the tests check this. Clear them before
committing:

    uv run jupyter nbconvert --clear-output --inplace notebooks/*.ipynb

## Limitations

This is an experiment, not a secure cipher. Don't use it to protect anything.

- There is no integrity protection. Decryption XORs the keystream back off and nothing checks
  the result, so flipping a bit of the ciphertext flips the same bit of the plaintext, and a
  wrong seed or nonce gives garbage instead of an error.
- Decrypting with different params also gives garbage without an error. The ciphertext holds only
  the nonce and the XORed bytes, so other params derive a different orbit and nothing notices.
- Reusing a nonce leaks the XOR of the two plaintexts. The same seed and nonce give the same
  keystream, so XORing the two ciphertexts cancels it out. The CLI makes a fresh 16 byte nonce
  for every message.
- Output isn't guaranteed to match across machines or library versions. The keystream depends on
  every floating point step of the integration. Repeated runs match on the one machine the tests
  pin (macOS arm64, Python 3.14.10, NumPy 2.5.4, REBOUND 5.2.2), but nothing has been checked
  anywhere else, and a mismatch would leave old ciphertexts undecryptable.
- The raw extractor's bits are numerical error. At the default 40 fraction bits they are worth
  2^-33 down to 2^-40, and the nudge sweep in `chaos.ipynb` found that below about 1e-10 the state
  stops following the dynamics after close passes. So those bits come from numerical error in the
  integration, not from chaos. The hashed extractor, the default, hashes whole samples, so its
  output depends on them too.
- Deriving the orbit is slow, and how slow depends on the seed and nonce. Candidates are drawn
  until one stays bound with no body escaping through the window, and checking a bound candidate
  integrates the whole 60 time units. With the defaults, 2198 of 2498 candidates over 300 seeds
  were rejected (88%), all for a body escaping or leaving, so a derivation tries about 8 on
  average. Single derivations took from 0.01 s to 28 s, with a median of 0.8 s, and since encrypt
  and decrypt each derive, a command can take from under a second to about a minute depending on
  the nonce. The evaluation also found a candidate whose check never finishes, so a seed and
  nonce that draw it hang.
- Messages are capped. The checks only cover the sampling window, so the keystream stops there:
  16032 bytes with the hashed extractor and 7515 with the raw one. Longer messages are refused.

[EVALUATION.md](EVALUATION.md) covers the rest: statistical tests on both extractors, how much the
output changes for nearby seeds and tiny perturbations, reproducibility across runs and
tolerances, finite precision, throughput against SHAKE-256 and ChaCha20, and an attack on a
reused keystream. It found no measurable benefit from the dynamics.
