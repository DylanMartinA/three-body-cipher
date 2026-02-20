# Evaluation

The brief asks whether chaotic three-body dynamics offer any measurable benefit over conventional
approaches. This evaluation found none. Every property of the keystream that looks good is either
supplied by SHA-256 and SHAKE-256 or matched by them at a small fraction of the cost, and the
dynamics add failure modes of their own: runs that silently stop following the physics, keystreams
that change with the integrator's tolerance or sample grid, and derivations that can stall outright.

The statistical tests below are diagnostics. Passing them is not evidence of security, and failing
them is only evidence of the specific structure each test looks for.

Unless the text says otherwise, every number here comes from a file in `results/2d/`, written by a
script in `scripts/` on macOS arm64 with Python 3.14.10, NumPy 2.5.4 and REBOUND 5.2.2. The
scripts wrote them to `results/` while the derivation was still 2D, and they were moved to
`results/2d/` as a baseline. `notebooks/evaluation.ipynb` plots the same files.

## What was measured

Unless a section says otherwise, the configs are 100 accepted configs from seeds that are SHAKE-256
of `evaluation 0`, `evaluation 1` and so on, with the all-zero nonce and the default params, keeping
the seeds that derive within 4 attempts. Candidates are independent draws, so the cap skips slow
derivations without changing which configs come out. Every section that uses these configs takes
them in the same order, so a config can be followed from one results file to the next by index.

    uv run python scripts/stats_report.py       # results/stats.json
    uv run python scripts/seed_flips.py         # results/seed_flips.json
    uv run python scripts/nudges.py             # results/nudges.json
    uv run python scripts/avalanche_table.py    # results/avalanche.md, from the two above
    uv run python scripts/lyapunov_survey.py    # results/lyapunov_survey.json
    uv run python scripts/repro.py              # results/repro.json, see the script for --other
    uv run python scripts/precision.py          # results/precision.json
    uv run python scripts/benchmark.py          # results/benchmark.json and results/rejections.json

## Some accepted orbits are broken

This turned up in the first results file and runs through all the others, so it comes first.
The derivation checks that a candidate is bound and that no body escapes through the window. It
does not check that the integration stays accurate.

- In 9 of the 100 evaluation configs the largest relative energy error over the run is above 1e-2,
  and in the worst two it is 7e4 and 2e5. 18 of the 100 are above 1e-6. (`energy_drift` in
  `results/2d/stats.json`.)
- In the rejection survey's 300 seeds, 10 accepted configs are above 1e-2 and 47 above 1e-6
  (`results/2d/rejections.json`). Across both samples that is 19 of 400 above 1e-2, about 5%.
- A bound triple cannot fly apart, but with that much energy added the bodies can. Two of the
  broken runs show no stretching at all over the window (log stretch 0 in
  `results/2d/lyapunov_survey.json`), which is what bodies coasting in straight lines give.
  Inspecting configs 81 and 82 directly, which was not saved to a results file, showed bodies
  hundreds to tens of thousands of units apart moving at speeds of several hundred.
- The escape detector cannot flag that state, because it only flags a body when the other two
  are still bound to each other.

The keystream from a broken run is still deterministic and still decrypts, but it is no longer
three-body motion. Where the breakage comes from was not pinned down for these configs. The stall
in the cost section shows two bodies passing closer than double precision can follow, which is a
likely cause, but it was not checked here.

## Statistics

Results: `results/2d/stats.json`.

Each config's raw and hashed keystreams were cut to the raw extractor's capacity of 7515 bytes
and tested next to SHAKE-256 streams of the same length: the NIST SP 800-22 monobit and runs
tests, a chi-square on the byte histogram, and the autocorrelation test from the Handbook of
Applied Cryptography at lags of 1 to 16 bits, 120 bits (one raw sample) and 256 bits (one hashed
block). That is 21 tests per stream. NIST passes a stream at p >= 0.01 and wants at least 97 of
100 streams to pass and the p-values spread evenly. Each test was also run once on all 100
streams of a source end to end (751,500 bytes), which can see a bias too small for one stream to
show.

- Per stream, all three sources pass at about 99%. Two of the 63 test and source pairs fall one
  short of 97: raw chi-square and hashed autocorrelation at lag 10, both 96 of 100. A perfect
  generator falls short like that about 2% of the time per pair, so about 1.2 misses are expected
  across 63. The SHAKE-256 control happened to have none. No p-value distribution failed NIST's
  evenness check.
- Pooled, the hashed and SHAKE-256 streams pass every test (lowest p 0.011 and 0.078). The raw
  streams fail the autocorrelation test at 120 bits (p = 3.8e-8, statistic -5.5, so bits one
  sample apart agree more often than chance) and are borderline on monobit (p = 0.0012).
- Both come from the broken runs. The only two raw streams that fail at 120 bits on their own are
  configs 81 and 82, the two worst (p of 3e-92 and 5e-66), and with the 9 broken configs left out
  the pooled raw tests at the default 40 fraction bits give p = 0.08 at 120 bits and 0.28 on
  monobit (`results/2d/precision.json`, 40 bits, `healthy`). Bodies coasting in straight lines would
  explain it: each value then changes by nearly the same amount every sample, so its low bits
  repeat a pattern.

So the hashed output looks random, as SHA-256 output does whatever goes into it, and the raw
output looks random except where the run has stopped being a three-body run.

## Sensitivity: the seed expansion against the dynamics

Results: `results/2d/seed_flips.json`, `results/2d/nudges.json`, `results/2d/avalanche.md`.

A one bit change to the seed and a tiny change to the initial conditions both scramble the
keystream, but for different reasons, and only the second has anything to do with chaos.

- Seed flips (20 seeds, 8 bit positions each, 160 pairs). The keystreams differ in 0.49997 of their
  raw bits and 0.49992 of their hashed bits on average, with spreads of 0.0021 and 0.0014 against
  0.0020 and 0.0014 for independent random streams of those lengths. No pair shares more than one
  leading byte. The flipped seed derives initial conditions at least 0.87 away across the fifteen
  values. This is SHAKE-256 doing its job before the simulation starts, so it says nothing about
  the dynamics.
- Initial-condition nudges (100 configs, body 1's x, from 1 ulp up to 1e-8, bypassing SHAKE-256).
  Within the keystream window every nudge changes the output from its first byte, for both
  extractors: the median count of identical leading bytes is 0 at every size, and the largest is
  14 raw bytes at 1e-15. The 10 time unit warm-up gives even a 1 ulp nudge time to move some
  value across a line of the 2^-40 grid before the first sample. Sampled from t = 0 instead, the
  outputs part after a median of 0.8 time units for 1 ulp (at most 3.0), 0.65 for 1e-15, 0.5 for
  1e-14 and 0.1 for 1e-13, and at the first sample from 1e-12 up. The first change is a quantized
  value crossing a grid line, which can happen long before the separation reaches the grid step.
- One exception: in one config a 1 ulp nudge left the entire window identical. There body 1
  starts at x = 0.0101, where one ulp is 1.7e-18 against a median of 5.6e-17 across the configs
  (`ulp_sizes` in `results/2d/nudges.json`). The difference is rounded away in the integration's
  first steps before the dynamics can grow it, so two different initial conditions give the same
  keystream.
- After the outputs part, the raw streams can stay partly alike: the lowest share of differing
  raw bits over the window is 0.37 at 1e-15 (hashed 0.48). Two values that differ by less than
  2^-33 often still share the top raw bits, so the raw bits only all differ once the separation
  has grown past that.

The dynamics do amplify small differences in the initial conditions fast. But an attacker never
gets to pick nearby initial conditions, because the seed goes through SHAKE-256 first, so the
amplification adds no security a hash doesn't already give. What it does add is the
reproducibility problem below.

## How chaotic the accepted configs are

Results: `results/2d/lyapunov_survey.json`. This uses `lyapunov_estimate`, which until this
evaluation timed its first interval from t = 0 when given a warm-up; that was fixed first.

Over each config's window (t = 10 to 60), a shadow run 1e-7 away grows by a total log stretch that
was compared with the two presets over the same window: the regular figure eight reaches 5.2 and
the chaotic Pythagorean problem 19.9.

- Of the 91 runs that kept their energy, 67 stretch at least as much as the Pythagorean problem, 22
  fall between the presets, and 2 stretch no more than the figure eight (1.1 and 4.1), so those two
  are regular orbits that merely don't eject a body. The median finite-time exponent is 0.60.
- Of the 9 broken runs, 7 stretch by 42 to 698 and 2 not at all, which is what bodies coasting in
  straight lines give, since a nudge to x then stays the same size.

So most accepted configs really are chaotic over the window, a few are not, and the derivation
can't tell which is which, or tell either from a broken run.

## Reproducibility

Results: `results/2d/repro.json`.

- The same config gives a bit-identical keystream across 300 repeated runs in one process, 100 runs
  in fresh interpreters, and under REBOUND 5.2.1 in a throwaway environment, which also derived the
  same 100 configs. 5.2.1 is only the previous patch release, and nothing was tried on another
  machine or platform.
- Changing IAS15's tolerance from 1e-9 to 1e-8 or to 1e-10 changes the keystream from the first
  sample in all 100 configs. Nothing survives.
- Stopping the integrator at extra times (every 0.05) or fewer (every 0.2), and comparing on the
  sample times both runs share, the outputs part a few samples after the warm-up (median t = 10.4
  and 10.6) and only about 3% of samples come out equal.

The keystream is therefore tied to one integrator, one tolerance, one sequence of stops, and
presumably one floating point environment. That is the sensitivity measured above, turned against
the user: any change anywhere in that stack makes every old ciphertext undecryptable, and nothing
in the format can detect it.

## Finite precision

Results: `results/2d/precision.json`, `results/2d/nudges.json`.

The raw extractor keeps the low 8 bits of each value on a grid of 2^-fraction_bits. Rerunning the
statistics across 8 to 56 fraction bits, on the healthy configs:

- At 8 and 12 bits the raw output fails many tests, and at 16 bits it fails the autocorrelation at
  120 bits (84 of 91 streams pass, against 88 needed). Its pooled p there is 0.73, because streams
  correlated in opposite directions cancel when pooled, which is why both counts are kept.
- From 20 to 48 bits it passes all 21 tests, per stream and pooled.
- From 52 bits it fails nearly everything: values above 2 have fewer than 52 bits after the point
  in a double, so their lowest bits are always zero.

With the broken configs included, some test fails at every setting, and values in the runs that
blew up are too large for int64 from 48 bits.

At 20 fraction bits every raw bit is worth at least 2^-20, about 1e-6, four orders of magnitude
above the 1e-10 where `chaos.ipynb` found the state stops following the dynamics after close
passes. The default 40 bits sit at or below that level, where the bits are numerical error. The
tests pass across the whole range in between, so they can't tell bits that come from the motion
from bits that come from rounding. Looking random is not evidence of chaos here.

## Cost and rejection

Results: `results/2d/benchmark.json`, `results/2d/rejections.json`, `results/2d/stall.json`.

300 seeds, SHAKE-256 of `derivation 0`, `derivation 1` and so on, with the zero nonce and the
default params, each derived with as many attempts as it needed, in its own process that would
have been stopped if one step went 300 s without finishing. None was. The baselines produce the
same number of bytes with `hashlib.shake_256` and with ChaCha20 from the `cryptography` package,
on the same machine, best of five timed batches.

| keystream | bytes per second, median over seeds |
| --- | --- |
| hashed, orbit already derived | 455,000 |
| hashed, counting the derivation | 18,000 |
| raw, orbit already derived | 211,000 |
| raw, counting the derivation | 8,400 |
| SHAKE-256 | 1.04e9 |
| ChaCha20 | 2.03e9 |

- The hashed keystream is about 2,300 times slower than SHAKE-256 once the orbit exists and about
  58,000 times slower counting the derivation, and ChaCha20 is twice as fast again. The slowest
  seed gave 455 bytes per second counting its derivation. A derivation also yields at most 16,032
  bytes, so no amount of waiting produces a longer keystream.
- A derivation took 0.83 s at the median, 5.4 s at the 90th percentile and from 0.013 s to 28 s
  overall. Encrypt and decrypt each derive. The README's earlier range was 0.04 s to 19 s.
- 2,198 of 2,498 candidates were rejected (88.0%): 2,175 for an escape inside the window and 23 for
  a body leaving at the last sample. None was unbound. A derivation tries 8.3 candidates on average.
  The README's earlier figure was 262 of 300 candidates (87%).
- Carried on to t = 300, the escape rejections ended up with a body really gone in 2,102 cases
  (95.6%), every body still bound in 61 (2.8%), the energy broken in 34 (1.5%) and 1 unresolved.
  So the detector's false alarms, such as flagging a member of a binary while the third body is on
  a wide bound excursion, are between 2.8% and 4.4% of its rejections. At that size they cost a
  few extra attempts and nothing else.
- None of the 300 derivations stalled, but one candidate found while trying out the survey never
  finished its window check. Two of its bodies start 0.16 apart, falling back together almost head
  on. With REBOUND stopping the run at a pair distance of 1e-10, it stops at t =
  0.46017170165669036; at 1e-12, at 0.46017170165669047, two ulps of t later. A stop at 1e-13 and
  the window check `derive_bodies` makes both ran past a minute without finishing, and while it
  was being found the check ran more than 25 CPU minutes without finishing. IAS15's steps have
  shrunk below what t can resolve. A seed and nonce that draw this candidate leave encryption and
  decryption waiting indefinitely, and nothing in the derivation guards against it.

## Keystream reuse

Function: `recover_with_reused_nonce` in `src/threebody/analysis.py`, tested in
`tests/test_analysis.py` and shown in the notebook.

Two messages encrypted with the same seed and nonce share a keystream. XORing the two ciphertexts
cancels it, and anyone who knows the first plaintext then reads the second, as far as the known
text reaches, without the seed and without running anything. The chaos plays no part: this holds
for any XOR stream cipher, and the only defense is never reusing a nonce, which the CLI does by
drawing a fresh one for every message. The construction also has no integrity check, so the same
XOR lets an attacker flip chosen plaintext bits.

## Conclusion

No measurable benefit was found. Taking each property in turn:

- Statistics. The hashed keystream's statistics are SHA-256's. The raw keystream passes where the
  run is healthy and fails where it isn't, and the tests pass equally on bits from the motion and
  bits from rounding. SHAKE-256 passes the same tests with none of the failure modes.
- Sensitivity. Sensitivity to the seed comes from SHAKE-256. Sensitivity to the initial conditions
  is real and fast, but an attacker never gets to choose nearby initial conditions, and the same
  sensitivity is what ties the keystream to one exact integration.
- Chaos. Most accepted orbits are chaotic over the window, a few are regular, and about 5% no
  longer follow the physics. The derivation can't tell these apart, and the output doesn't show
  the difference after hashing.
- Reproducibility. Repeats match bit for bit on one machine and one patch release apart, and
  nothing survives a change of tolerance or sample grid. A conventional cipher is specified to
  the bit and has no such dependence.
- Cost. Thousands to tens of thousands of times slower than SHAKE-256 or ChaCha20, capped at
  16,032 bytes per derivation, with derivation times from milliseconds to not finishing at all
  for at least one candidate.
- Nonce reuse. Exactly as broken as any XOR stream cipher, and the dynamics don't change that.

Nothing beyond nonce reuse was attempted as an attack, and the statistical battery is small: 21
tests, not the full NIST suite or TestU01. Neither limit changes the answer, because nothing
measured here gives the dynamics an advantage to defend.

## Open problems

These change what every seed derives, so they were measured and left alone:

- The derivation accepts runs whose energy has drifted far from the start, about 5% of accepted
  configs past 1e-2.
- A candidate can stall the derivation outright, and nothing bounds the time a derivation takes.
- The escape detector raises false alarms on between 2.8% and 4.4% of its rejections.

And one that is untested: whether any of the keystreams match on another machine, operating
system or NumPy release.
