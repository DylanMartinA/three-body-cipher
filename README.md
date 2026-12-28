# Three-Body Cipher

[Open the interactive demo](https://threebodyencryption.dev/) · [Run locally](#install) · [Read the evaluation](EVALUATION.md)

Does adding a chaotic three-body simulation improve a cipher? In this experiment, I found
no measurable benefit from adding the orbital dynamics. The interactive demo lets you
compare trajectories, and the evaluation documents how I tested the idea.

> **Use sample data only.** The static demo uses published keys and precomputed orbits.
> Keep private messages and real keys out of the demo. The local app is experimental too.

![Three initially stationary bodies follow different paths until one escapes](images/pythagorean.png)

> **Project history**
> An earlier version of this project was on a computer I lost access to in college. I
> reconstructed part of the project history, so some early commit dates are approximate.

## Explore the project

- **In the browser**, the [static demo](https://threebodyencryption.dev/) plays back four
  prepared systems and includes a guided write-up. No installation is needed.
- **On your computer**, the [web app](#web-app) runs new simulations through a local Python API
  using [REBOUND](https://rebound.readthedocs.io/).
- **In the source**, start with the [notebooks](#notebooks) or the [tests](#tests).

## How it works

### From a seed

1. A 32 byte secret seed and a 16 byte public nonce go through SHAKE-256, which draws three
   masses, and positions and velocities in x, y and z. Candidates are drawn again until one is
   bound, its integration neither stalls nor drifts, and no body escapes, or is on its way out,
   by the end of the keystream window.
2. REBOUND integrates the system with IAS15, in 3D with G = 1. After a 10 time unit warm-up, the
   state is sampled every 0.1 time units for 50 time units, 501 samples in all. The
   figure-eight and Pythagorean presets in the notebooks stay in the plane.
3. A candidate drifts if its relative energy error at any sample, against its energy at t = 0,
   passes 1e-3. Three bodies on their own keep their energy exactly, so drift can only come from
   the integration. Over 3300 seeds no 3D candidate that passed the escape checks drifted past
   2e-4, while the broken runs the 2D evaluation found were all past 1e-2.
4. A run stalls when IAS15 wants a step under 1e-14, too short to move the clock. Left alone,
   IAS15 keeps shrinking its steps and never reaches the next sample, or comes out of the pass
   with garbage. The check only reads the step sizes, so it is deterministic and leaves every
   other run unchanged. During derivation a stall rejects the candidate; anywhere else the run
   stops with an error instead of hanging.
5. Each sample's 21 values, the positions and velocities in x, y and z and the three pair
   distances, are fixed to a grid of 2^-40. The default hashed extractor turns each sample into a
   32 byte SHA-256 block. The raw extractor keeps the low 8 bits of each value instead.
6. The message is XORed with the keystream, and the ciphertext is the nonce followed by the XORed
   bytes.

![The orbit a demo seed and nonce derive in 3D, over the keystream window](images/derived_orbit.png)

![The first 64 samples of that orbit's keystream from each extractor, one row per sample](images/keystream_bits.png)

### From a public system and a secret key

The public system is three bodies anyone can see. The app says whether one passes the checks a
seed's candidate goes through, which the keyed orbits near it have to pass too. SHAKE-256 of a 32
byte secret key, a 16 byte nonce and a counter offsets each of the 18 positions and velocities by
up to the spread either way, 1e-6 by default and never under 1e-7. The masses stay as they are.
The result is moved to its center of mass frame and goes through the same checks, with the next
counter after a rejection, and the accepted orbit gives the keystream as in steps 2 to 5. The
ciphertext starts with a format tag, the nonce, the spread and the public system's 21 values, then
the XORed bytes, so only the key is secret.

### With public keys

Each side has an X25519 keypair. For every message the server makes a one-time keypair and a
nonce, and SHAKE-256 of the X25519 shared secret and both public keys gives the secret key for the
keyed derivation above. The ciphertext puts the one-time public key in front of the keyed header,
so the recipient's private key gives the same shared secret, the same secret key and the same
keyed orbit. The orbits play no part in agreeing the key; the evaluation found they can't.

## Install

The Python package requires Python 3.14 or newer. From the repository root, use
[uv](https://docs.astral.sh/uv/) to install the locked dependencies.

    uv sync --locked

This also installs the dev dependencies, which include JupyterLab and ipywidgets for the
notebooks. For the web app, use Node.js 24 and install the frontend packages once.

    npm --prefix web ci

## Web app

The app in `web/` draws the public and keyed orbits in 3D, and encrypts and decrypts with keys
held in the page. From the project root, start the API in one terminal:

    uv run threebody serve

and the app in another:

    npm --prefix web run dev

and open http://127.0.0.1:5173. The app's dev server passes `/api` on to port 8000, so leave the
API on its default port. If the API isn't running, the app says so instead of drawing anything.

The panel on the right has three sections, one open at a time. System picks a starting system,
or draws a random one, and has a field for each body's mass, position and velocity; the line
under them says whether the system can carry a keyed orbit. Keys holds the keys, and Message
encrypts and decrypts. The bar along the bottom plays the run, sets the spread of the keyed orbit
and shows how far it has moved from the public one. Drag the scene to rotate it, scroll to zoom,
and use Reset view to frame the orbits again.

With a shared secret key, both sides hold the same key:

1. Under Keys, keep Shared secret key and press Generate, or paste a key someone gave you. The
   keyed orbit appears bright over the faint public one.
2. Under Message, type a message, press Encrypt, and copy the ciphertext. Each message gets a
   fresh nonce.
3. To read one, paste the ciphertext and press Decrypt. The system, spread and nonce come from
   its header, and the orbit it was made with is drawn.

With public keys, each side has a keypair, and a message goes to the recipient's public key:

1. Under Keys, choose Public keys and press Generate, or paste a private key you copied earlier.
   Your public key is shown in full for others to send you messages.
2. Paste the recipient's public key, or press Use mine to send a message to yourself.
3. Under Message, type a message and press Encrypt. The scene shows the public system until
   then, since the server makes a one-time key for every message and derives the keyed orbit
   from it.
4. Decrypt reads the ciphertext's format and uses your private key or the shared secret key to
   match, switching Keys over if needed.

To try it alone: choose Public keys, Generate, Use mine, encrypt a message, copy its ciphertext
into the field under it, and press Decrypt. Then Generate a new keypair and decrypt the same
ciphertext again: a wrong private key gives bytes that aren't text, shown as hex, and a different
keyed orbit, just as a wrong secret key does.

Keys exist only in the open page. Nothing stores them, so reloading or closing the page loses
them; copy any you want to keep. The secret key and your private key show only their first four
digits, and reach the API only in request bodies. Keypairs come from the browser's WebCrypto
X25519, and a browser without it says so under Keys, where it can still encrypt to a recipient's
public key.

## Static site

The static site is the web app without the API, for any host that serves files. Its first screen
is the app, and the writeup in `web/content/writeup.md` is rendered under it when the site is
built. From the project root:

    npm --prefix web run build:static

writes the whole site to `web/dist-static`, ready to upload as it is. To look at it locally:

    cd web && npx vite preview --outDir dist-static

and open the address it prints. The build expects to sit at the root of its domain. For a
subpath, pass the path on, and the data and figure paths follow it:

    npm --prefix web run build:static -- --base /three-body/

The site never calls the API. It replays orbits prepared by `scripts/export_static.py` in
`web/public/static-data`: four systems (demo seed 2 and demo nonce 2, which the page starts on,
demo seed 5 and demo nonce 3, the figure eight and the Pythagorean problem), the demo key's keyed
orbit for each at spreads of 1e-6, 1e-3 and 1e-1, a wrong key's orbit at 1e-6, and one message
encrypted to a demo public key. That is about 5.4 MB, 2.1 MB gzipped. Encrypt and Decrypt run in
the page on those keystreams, so only ciphertexts made there decrypt, and every message on one
system and spread shares a keystream. Random, Generate and Use mine are hidden, and the body
fields only show their values, since those need the simulation. Below 800 px wide, the panel
moves under the scene.

The demo key, the wrong key and the demo keypair are published with the site on purpose. Each
comes from a fixed label anyone can hash, the page labels them as published, and they protect
nothing.

The writeup's figures are PNGs in `web/public/figures`, drawn in the page's colors by
`scripts/site_figures.py`. The favicon is `web/public/favicon.svg`, and `scripts/favicon.py` draws
its PNG fallbacks for older browsers and iOS from it. The output of these scripts is committed, so
a build needs only npm. Run them again after changing anything they draw from:

    uv run python scripts/export_static.py
    uv run python scripts/site_figures.py
    uv run python scripts/favicon.py

## Command line

The `threebody` command makes a seed, and encrypts and decrypts files with it, in the seed format.

    uv run threebody keygen seed.hex
    uv run threebody encrypt --seed-file seed.hex message.txt message.enc
    uv run threebody decrypt --seed-file seed.hex message.enc message.out

`keygen` writes a random 32 byte seed as hex to a new file that only you can read, and refuses to
overwrite a file that already exists. `encrypt` makes a fresh 16 byte nonce for every message and
writes it in the clear at the front of the output. `decrypt` reads the nonce back from there and
writes the decrypted bytes as they are, without checking them, so a wrong seed gives garbage
rather than an error. Encrypting and decrypting each derive the orbit first, which takes from about
0.01 s to 1 s depending on the nonce.

Both commands take `--params` with a JSON file of public params, and use the built-in defaults
when it is left out. Decrypting needs the same params that encrypted. The defaults, as a params
file:

    {
        "keystream": {
            "warmup": 10.0,
            "duration": 50.0,
            "sample_interval": 0.1,
            "fraction_bits": 40,
            "extractor": "hashed",
            "low_bits": 8
        },
        "seeding": {
            "mass_range": [0.5, 1.5],
            "position_range": [-1.0, 1.0],
            "velocity_range": [-0.5, 0.5],
            "escape_distance": 5.0,
            "max_energy_drift": 0.001,
            "max_attempts": 256
        }
    }

## Local API

`threebody serve` runs the JSON API the web app talks to. It listens on 127.0.0.1 only, on port
8000 unless `--port` says otherwise, and has no option to listen anywhere else. Ctrl+C stops it,
waiting at most 2 s for a request still running before abandoning it.

    uv run threebody serve
    uv run threebody serve --port 8001

FastAPI's docs page at http://127.0.0.1:8000/docs lists every endpoint with its request and
response shapes, and can send requests from the browser. The page loads Swagger UI from a CDN, so
it needs a network connection; http://127.0.0.1:8000/openapi.json has the same description
offline.

- `/api/derive`, `/api/encrypt` and `/api/decrypt` work in the seed format. A key is a seed and
  nonce as hex, or a demo seed and nonce by name from `/api/demo-keys`; decrypting takes only the
  seed, since the nonce is at the front of the ciphertext.
- `/api/systems`, `/api/systems/random` and `/api/validate` give starting systems and say whether
  a system can carry a keyed orbit.
- `/api/keyed/derive`, `/api/keyed/encrypt` and `/api/keyed/decrypt` work with a public system and
  a secret key, and `/api/public-key/encrypt` and `/api/public-key/decrypt` with public keys.
  `/api/keyed/derive` and both public key endpoints also send back the public and keyed orbits
  from the same runs the keystream came from, which is all the app draws.
- `/api/run` runs a preset or three bodies next to a nudged copy, for comparison.

Seeds, nonces, secret keys and private keys travel only in POST bodies, and no seed, secret key
or private key appears in a URL, a log line, an error or a response. Errors are
`{"detail": "..."}`, with 400 for a request that is malformed and 422 for one the physics can't
serve, such as bodies whose integration stalls.

    curl -s http://127.0.0.1:8000/api/derive -H 'content-type: application/json' \
        -d '{"key": {"demo_seed": "demo seed 2", "demo_nonce": "demo nonce 2"}}'

## Notebooks

The notebooks in `notebooks/` call into the `threebody` package. Start JupyterLab from the project
environment:

    uv run jupyter lab

- `examples.ipynb` has four short scenarios: the figure eight, the Pythagorean problem's chaos and
  escape, a demo key's orbit and keystream, and an orbit the 2D derivation accepted whose
  integration broke, the kind derivation now rejects for drift.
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
  preset, and a play control that steps through the run. Beside the run is a copy with one
  velocity nudged by an adjustable amount, with the separation between them and the energy error
  of each. It can open REBOUND's browser viewer on the current sample, and its web server can be
  reached from the local network while it runs. Below the controls, a panel follows a demo seed
  and nonce through the derived orbit and keystream to a ciphertext, with encrypt and decrypt
  buttons.

Notebooks are committed with outputs cleared, and the tests check this. Clear them before
committing:

    uv run jupyter nbconvert --clear-output --inplace notebooks/*.ipynb

## Tests

    uv run pytest
    npm --prefix web test

The Python tests take about a minute and include a smoke test that runs every notebook, skipping
cells tagged `skip-execution`, which start the viewer's web server. `npm --prefix web run
typecheck` checks the app's types.

## Findings

[EVALUATION.md](EVALUATION.md) has the full evaluation: statistical tests on both extractors, how
much the output changes for nearby seeds and tiny perturbations, how chaotic the accepted orbits
are, reproducibility across runs and tolerances, finite precision, throughput against SHAKE-256
and ChaCha20, an attack on a reused keystream, keyed derivation, and why the orbits can't give
public-key encryption. Every number in it comes from a file in `results/`, written by a script in
`scripts/`. It found no measurable benefit from the dynamics.

Sensitivity to the initial conditions is real and fast. A copy of the Pythagorean problem with
one coordinate moved by 1e-8 parts from the original within the run. But an attacker never gets
to choose nearby initial conditions, and the same sensitivity ties the keystream to one exact
integration: nothing survives a change of the integrator's tolerance or sample grid. Sensitivity
to the seed comes from SHAKE-256, before the simulation starts.

![Phase space separation between the Pythagorean problem and a copy with body 1's x moved by 1e-8](images/separation.png)

The hashed keystream's statistics are SHA-256's. The raw keystream passes the tests where the run
is healthy and fails where it isn't, and the tests pass just as well on bits that come from
rounding as on bits that come from the motion.

About 5% of the orbits the 2D derivation accepted no longer followed the physics, because it
checked that a candidate was bound and that no body escaped, not that the integration stayed
accurate. In config 83 of the 2D evaluation the relative energy error jumps to 0.04 between two
samples at t = 22.7 and stays there. Its keystream still decrypted, but from there on it no
longer came from three-body motion. The derivation now rejects a candidate like this for drift,
and in the 3D rerun no accepted orbit came near: the largest energy error across 100 configs was
3.4e-10.

![Relative energy error over the keystream window of config 83 from the 2D evaluation, which the drift check now rejects](images/broken_energy.png)

The hashed keystream is about 1,400 times slower than SHAKE-256 once the orbit exists, and about
7,000 times slower counting the derivation.

![Keystream bytes per second against SHAKE-256 and ChaCha20, on a log scale](images/throughput.png)

Keyed derivation was measured on 11 public systems, with 24 candidates each at every spread from
1e-12 to 1e-1. At the default 1e-6, 34.8% of candidates were rejected, 1.53 per derivation, and
the keyed orbit started the window a median 3.8e-4 from the public one and parted from it past
0.1 during the window in 86% of accepted candidates, about where the app's orbit view shows two
trails. Below 1e-7 some candidates started values within 2^-32 of the public run's, which is where
the minimum spread comes from. Keyed derivation changes where the initial conditions come from,
not how the keystream is made from them.

Public keys can't come from the orbits. An orbit has no trapdoor: the dynamics, the integrator
and the public system are public, and whatever reproduces a run for the two parties reproduces it
for anyone. The most natural construction was measured anyway, a key exchange from the flow, in
which each side runs a public system for a secret time, publishes the state, and runs the other
side's state for its own time. Over 280 exchanges on the app's starting systems the two sides
never ended on the same state. Their 40-bit quantized states matched in 100 of 112 exchanges with
a total time of 5 or less and in none at 60, and their first keystream blocks matched in 44 of
280. An eavesdropper who knew the public system and one published state found that side's secret
time exactly, by bisecting fresh runs, in all 70 searches, a median 0.069 s each, and the key
computed from it matched that side's bit for bit every time. So the app's public keys come from
X25519, and their security is X25519's, not the orbits'.

The images here are saved to `images/` from fixed inputs by

    uv run python scripts/readme_images.py

## Limitations

This is an experiment, not a secure cipher. Don't use it to protect anything.

- There is no integrity protection. Decryption XORs the keystream back off and nothing checks
  the result, so flipping a bit of the ciphertext flips the same bit of the plaintext, and a
  wrong seed or nonce gives garbage instead of an error.
- The keyed and public-key headers aren't authenticated either. Nothing checks the nonce, spread,
  public system or one-time public key unless a change puts a value out of range. Most changes
  give garbage without an error, and some are absorbed by rounding: on a test ciphertext for the
  system demo seed 2 and demo nonce 2 derive, flipping the lowest bit of one of the 22 numbers in
  the header still gave back the message for 12 of them, the spread among them.
- Decrypting with different params also gives garbage without an error. No format carries the
  params, so other params derive a different orbit and nothing notices.
- Reusing a nonce leaks the XOR of the two plaintexts. The same seed and nonce give the same
  keystream, so XORing the two ciphertexts cancels it out. The CLI makes a fresh 16 byte nonce
  for every message, and the app never encrypts two messages with one nonce, but the API's seed
  and keyed encrypt endpoints use a nonce they are given.
- Output isn't guaranteed to match across machines or library versions. The keystream depends on
  every floating point step of the integration. Repeated runs match on the one machine the tests
  pin (macOS arm64, Python 3.14.10, NumPy 2.5.4, REBOUND 5.2.2), but nothing has been checked
  anywhere else, and a mismatch would leave old ciphertexts undecryptable.
- Decryption on a different machine is untested. Every ciphertext here was made and opened on
  that one machine. The recipient derives the orbit again, so a sender and recipient whose
  integrations differ in a single step would get different keystreams, and the recipient would
  get garbage without an error.
- The raw extractor's bits are numerical error. At the default 40 fraction bits they are worth
  2^-33 down to 2^-40, and the nudge sweep in `chaos.ipynb` found that below about 1e-10 the state
  stops following the dynamics after close passes. So those bits come from numerical error in the
  integration, not from chaos. The hashed extractor, the default, hashes whole samples, so its
  output depends on them too.
- The minimum spread of 1e-7 is measured, not proven. Below it, some keyed candidates started
  values within 2^-32 of the public run's, inside the 8 low bits the raw extractor keeps at 40
  fraction bits, so part of a keyed keystream could follow from the public system alone. From 1e-7
  up none of the 264 candidates measured at each spread did, on 11 systems. At 1e-7 the offsets
  also span about 213 bits by phase space volume, far too many to search.
- Deriving the orbit is slow, and how slow depends on the seed and nonce. Candidates are drawn
  until one stays bound with no body escaping through the window, and whose integration neither
  stalls nor drifts in energy past 1e-3, and checking a bound candidate integrates the whole 60
  time units. With the defaults, 652 of 952 candidates over 300 seeds
  were rejected (68%), all for a body escaping or leaving, so a derivation tries about 3 on
  average. Single derivations took from 0.01 s to 1.0 s, with a median of 0.08 s, and since
  encrypt and decrypt each derive, a command can take from a hundredth of a second to about a
  second depending on the nonce.
- The stall guard doesn't bound a derivation's time outright. It stops any run in which IAS15
  wants a step under 1e-14. During derivation that candidate is rejected and the next one drawn,
  so the candidate the 2D evaluation found hanging is now rejected in milliseconds; anywhere else
  the run stops with an error. It reads only step sizes, never the clock, so decryption repeats it
  exactly. Its gap is a run whose steps stay just above 1e-14, which would crawl instead of
  stopping. The 3D survey found none: no candidate wanted a step under 1e-11.
- A crafted ciphertext can cost around 13 minutes of computation before decryption fails. Keyed
  derivation stops any run at 1,000,000 IAS15 steps, about 3 s here, but a header can carry a
  public system that finishes just under that, with a body on its way out, so that each of the 256
  candidates integrates nearly as long before it is rejected. A header with two bodies 0.0065
  apart and the third leaving took 12.7 minutes to fail here, for every candidate an escape.
- Messages are capped. The checks only cover the sampling window, so the keystream stops there:
  16032 bytes with the hashed extractor and 10521 with the raw one. Longer messages are refused.
- Keys exist only in the open page. The app stores nothing, so reloading or closing it loses the
  secret key and the keypair, and the only way to keep one is to copy it out. The secret key and
  the private key do reach the local API in request bodies, since the server derives the orbits.
