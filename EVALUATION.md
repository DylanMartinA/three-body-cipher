# Evaluation

The brief asks whether chaotic three-body dynamics offer any measurable benefit over conventional
approaches. This evaluation found none. Every property of the keystream that looks good is either
supplied by SHA-256 and SHAKE-256 or matched by them at a small fraction of the cost, and the
dynamics add failure modes of their own: runs that silently stop following the physics, keystreams
that change with the integrator's tolerance or sample grid, and derivations that can stall outright.

That answer comes from the first evaluation, on the 2D derivation, which the sections below keep
as the baseline. The derivation has since moved to 3D and gained drift rejection and a stall guard.
[The 3D rerun](#the-3d-rerun) measures everything again, says what each change did, and comes to
the same answer. The last two sections cover [keyed derivation](#keyed-derivation), where a secret
key offsets a public system, and why [the orbits can't give public-key
encryption](#public-keys-from-the-orbits).

The statistical tests below are diagnostics. Passing them is not evidence of security, and failing
them is only evidence of the specific structure each test looks for.

Unless the text says otherwise, every number in the 2D sections comes from a file in
`results/2d/`, written by a script in `scripts/` on macOS arm64 with Python 3.14.10, NumPy 2.5.4
and REBOUND 5.2.2. The scripts wrote them to `results/` while the derivation was still 2D, and they
were moved to `results/2d/` as a baseline. The 3D rerun's numbers come from the files the same
scripts wrote to `results/` afterwards. `notebooks/evaluation.ipynb` plots both side by side.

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

## The 3D rerun

Everything above is the 2D baseline, as it was measured. The derivation then changed in three
ways, and every script ran again on the new one, on the same machine and versions, writing to
`results/`. Unless the text says otherwise, every number in this section comes from the file of
the same name there.

### What changed

- 3D. Each body also draws z from the position range and vz from the velocity range, so a sample
  holds 21 values instead of 15: a raw sample is 168 bits instead of 120, and the raw keystream
  holds 10,521 bytes instead of 7,515. The seed expansion's domain moved to v2 with the extra
  draws, so the same seed labels now derive different orbits. The samples below have the 2D sizes
  and labels, but they are not the same configs.
- Drift rejection. A candidate whose relative energy error, against its energy at t = 0, passes
  1e-3 at any sample is rejected. The threshold is `max_energy_drift` in the public params.
- The stall guard. A run stops when IAS15 proposes a step under 1e-14, outside the step cut short
  to land on a sample. The derivation rejects that candidate as a stall, and anywhere else the run
  raises an error instead of hanging.

The scripts changed only where the 3D state or the new checks needed it. The autocorrelation lag
for one raw sample now comes from the state size, so it is 168 bits. The rejection survey counts
every rejection reason, carries on only escape and leaving rejections, and runs each window check
a second time, untimed, to count IAS15's steps and keep the smallest step it proposed where the
stall guard looks. `scripts/stall.py` rebuilds its candidate from the bodies recorded in
`results/2d/stall.json`, since its seed derives something else now. Every script ran at its 2D
sample size, the longest being the rejection survey at about 8 minutes, so no sample was cut. The
comparison with REBOUND 5.2.1 is the one measurement that couldn't be repeated, for the reason
given under reproducibility.

    uv run python scripts/stall.py              # results/stall.json

### What each change did

Each measurement's headline next to its 2D value. The sections after the table give the detail
and say which change each difference comes from.

| measurement | 2D | 3D |
| --- | --- | --- |
| evaluation configs with energy error past 1e-2 | 9 of 100 | none, largest 3.4e-10 |
| survey configs with energy error past 1e-2 | 10 of 300 | none, none past 1e-6 |
| raw keystream, pooled autocorrelation one sample apart | p = 3.8e-8 | p = 0.39 |
| raw keystream, pooled monobit | p = 0.0012 | p = 0.94 |
| seed flips, mean share of hashed bits differing | 0.49992 | 0.49965 |
| 1 ulp nudge, median time to part from t = 0 | 0.8 | 1.8 |
| healthy configs stretching at least as much as the Pythagorean | 67 of 91 | 59 of 100 |
| healthy configs, median finite-time Lyapunov exponent | 0.60 | 0.44 |
| windows identical after a tenfold tolerance change | 0 of 200 | 0 of 200 |
| keystreams identical under REBOUND 5.2.1 | 100 of 100 | can't run there |
| raw grids passing every test, healthy configs | 20 to 48 bits | 20 to 48, two near misses at 24 |
| candidates rejected | 88.0% | 68.5% |
| derivation time, median and slowest | 0.83 s and 28 s | 0.084 s and 1.0 s |
| hashed keystream counting the derivation, times slower than SHAKE-256 | 58,000 | 7,000 |
| escape detector false alarms, share of its rejections | 2.8% to 4.4% | 6.0% |
| known candidates that hang the derivation | 1 | none, that one is rejected in 4 ms |

#### Broken orbits

None of the 100 evaluation configs has a relative energy error past 1e-6, and the largest is 3.4e-10
(`energy_drift` in `results/stats.json`). None of the 300 survey configs passes 1e-6 either
(`results/rejections.json`). Neither new check took anything out to get there: of the survey's 952
candidates, none was rejected for drift or a stall. So in these samples the difference comes from
3D itself, whose candidates that pass the escape checks also keep their energy. The checks still
catch the 2D failures they were built for: from their recorded bodies, config 83 of the 2D
evaluation is rejected for drift and config 82 as a stall (`tests/test_seeding.py`), and the 2D
derivation accepted both.

#### Statistics

Results: `results/stats.json`.

The streams are 10,521 bytes, the 3D raw capacity, and the lag one raw sample apart is 168 bits.

- Per stream, every source passes at about 99%. The only test and source pair short of 97 is
  SHAKE-256's autocorrelation at lag 6, with 96 of 100, against about 1.2 such misses expected
  across the 63 pairs. No p-value distribution failed NIST's evenness check.
- Pooled, all three sources pass every test, with lowest p-values of 0.029 for raw
  (autocorrelation at lag 7), 0.018 for hashed and 0.042 for SHAKE-256.
- The 2D raw failures one sample apart and on monobit came from the broken runs, and with none
  left they are gone: p = 0.39 at 168 bits and 0.94 on monobit. Two raw streams fail at 168 bits
  on their own, at p of 0.0047 and 0.0097, about what 100 streams give by chance.

Change: 3D, through the broken runs being gone. The hashed and SHAKE-256 results are as they were.

#### Sensitivity

Results: `results/seed_flips.json`, `results/nudges.json`, `results/avalanche.md`.

- Seed flips are unchanged in substance. On average 0.49974 of raw bits and 0.49965 of hashed bits
  differ, with spreads of 0.0016 and 0.0016 against 0.0017 and 0.0014 for independent random
  streams, no pair shares more than one leading byte, and the flipped seeds derive configs at
  least 1.32 apart across the 21 values. This is still SHAKE-256.
- Nudges part the outputs more slowly. Sampled from t = 0, the median time to part is 1.8 time
  units for 1 ulp (2D 0.8), 1.5 for 1e-15 (0.65), 0.8 for 1e-14 (0.5) and 0.2 for 1e-13 (0.1),
  with maxima of 8.8, 5.8, 3.4 and 1.2 against 3.0, 2.9, 1.8 and 0.6. From 1e-12 up they still
  part at the first sample.
- Inside the window the median nudge still changes the hashed output from its first byte at every
  size, but no longer every config does: at 1e-15 one config kept its first 1,120 hashed bytes, 35
  samples, and at 1e-14 one kept 96. In 2D no config kept more than one hashed byte from 1e-15 up.
- A 1 ulp nudge left the whole window unchanged in 3 configs (2D: 1), where one ulp of x was
  3.5e-18, 8.7e-19 and 1.1e-19 against a median of 5.6e-17 (`ulp_sizes`). Those three never part
  from t = 0 either.
- After the outputs part, the raw streams stay more alike: the lowest share of differing raw bits
  at 1e-15 is 0.021 (2D 0.37), and of hashed bits 0.32 (2D 0.48).

Change: 3D. Config by config, the time to part doesn't track the log stretch over the window: the
rank correlations at 1 ulp, 1e-15 and 1e-14 are between -0.17 and -0.07, computed from
`nudges.json` and `lyapunov_survey.json`. So the lower stretch below doesn't explain the later
parting, and what does wasn't pinned down.

#### How chaotic the accepted configs are

Results: `results/lyapunov_survey.json`.

The presets give the same references as in 2D, 5.2 and 19.9, since they stay planar. Of the 100
3D configs, all of which kept their energy, 59 stretch at least as much as the Pythagorean
problem, 35 fall between the presets and 6 stretch no more than the figure eight (0.9 to 2.0),
against 67, 22 and 2 of the 91 healthy 2D configs. The median finite-time exponent is 0.44,
against 0.60. So the accepted 3D orbits are less chaotic over the window and more of them are
regular, and the derivation still can't tell which is which.

Change: 3D.

#### Reproducibility

Results: `results/repro.json`.

- The same config gives a bit-identical keystream across 300 repeated runs in one process and 100
  runs in fresh interpreters, which also derived the same 100 configs.
- A tenfold change in IAS15's tolerance, either way, still leaves no window identical, and the
  median config parts at the first sample.
- With extra stops (every 0.05) or fewer (every 0.2), the outputs part at a median of t = 10.6 and
  11.0 (2D 10.4 and 10.6), and 8.6% and 10.2% of samples come out equal, against about 3%.
- The comparison with REBOUND 5.2.1 couldn't be repeated. 5.2.1 can't set a heartbeat from Python,
  because `_hb` is missing from its `Simulation.__slots__`, which 5.2.2 fixed. The stall guard is a
  heartbeat, so every run fails there with an `AttributeError`. 5.2.2 is the latest release, and
  the project already requires it. The code now runs on REBOUND 5.2.2 only, and whether a later
  release gives the same keystream is untested.

Change: the stall guard, for the REBOUND requirement. The small shift with changed stops comes
with the 3D configs.

#### Finite precision

Results: `results/precision.json`.

No 3D config drifted past 1e-2, so all 100 are healthy and both groups are the same. The pattern
matches the 2D healthy configs:

- At 8 and 12 bits the raw output fails 18 and 3 tests.
- At 16 bits it fails the autocorrelation one sample apart, with 88 of 100 streams passing against
  97 needed, and this time pooled too (p = 8.6e-5, where the 2D healthy configs gave 0.73).
- From 20 to 48 bits it passes all 21 tests, except at 24 bits, where the autocorrelation at lags
  11 and 14 each fall one stream short with pooled p of 0.33 and 0.85. That is about what chance
  gives across 13 grids of 21 tests.
- From 52 bits it fails nearly everything.

Nothing overflowed int64 at any setting; in 2D the broken runs did from 48 bits. The 2D
conclusion stands: the tests pass at 20 bits, where every raw bit is worth at least about 1e-6,
and at the default 40, where the bits are numerical error, so they can't tell the two apart.

Change: 3D, through the broken runs being gone.

#### Cost and rejection

Results: `results/benchmark.json`, `results/rejections.json`, `results/stall.json`.

The same 300 seeds and method as in 2D. SHAKE-256 and ChaCha20 measured the same as in 2D, at
1.04e9 and 2.05e9 bytes per second, so the timings compare.

| keystream | bytes per second, median over seeds, 2D | 3D |
| --- | --- | --- |
| hashed, orbit already derived | 455,000 | 753,000 |
| hashed, counting the derivation | 18,000 | 148,000 |
| raw, orbit already derived | 211,000 | 489,000 |
| raw, counting the derivation | 8,400 | 97,000 |
| SHAKE-256 | 1.04e9 | 1.04e9 |
| ChaCha20 | 2.03e9 | 2.05e9 |

- The hashed keystream is about 1,400 times slower than SHAKE-256 once the orbit exists (2D 2,300)
  and about 7,000 times slower counting the derivation (2D 58,000). The slowest seed gave 15,000
  bytes per second counting its derivation (2D 455). A derivation still yields at most 16,032
  hashed bytes, and now 10,521 raw.
- A derivation took 0.084 s at the median, 0.45 s at the 90th percentile and from 0.010 s to 1.0 s
  overall, against 0.83 s, 5.4 s and 0.013 s to 28 s.
- 652 of 952 candidates were rejected (68.5%): 644 for an escape inside the window and 8 for a
  body leaving at the last sample. None was unbound, drifted or stalled. A derivation tries 3.2
  candidates on average, against 8.3.
- Carried on to t = 300, 613 of the 652 escape and leaving rejections had a body really gone
  (94.0%) and 39 had every body still bound (6.0%). None broke its energy and none was
  unresolved, so the detector's false alarms are 6.0% of its rejections, up from between 2.8% and
  4.4%. Over 300 derivations they cost 39 extra candidates.
- No candidate proposed a step under 1e-11, three decades above the stall guard's 1e-14
  (`candidates_by_smallest_step`), so nothing crawled along just above it. The ten slowest
  derivations, 0.72 s to 1.0 s, took 221,000 to 353,000 steps across their candidates, up to
  345,000 in one window check, with smallest steps between 2.9e-9 and 1.2e-5
  (`slowest_derivations`). Their time goes on many ordinary steps, not on tiny ones.
- The candidate that hung the 2D derivation, rebuilt from its recorded bodies, stops at the same
  times as in 2D under REBOUND's distance limits, and the window check `derive_bodies` makes now
  rejects it as a stall in 4 ms. In 2D that check ran past a minute (`results/2d/stall.json`).

Change: 3D for the rejection rate, the attempts, the derivation times and the throughput. The stall
guard for the hang.

#### Keystream reuse

Unchanged. The attack XORs two ciphertexts and never touches the dynamics.

### The brief's question again

The 3D rerun found no measurable benefit either.

- Statistics. The hashed keystream's statistics are still SHA-256's. The raw keystream now passes
  every test, since no accepted run is broken, but it passes from 20 to 48 fraction bits alike, so
  passing still doesn't separate bits from the motion from bits from rounding.
- Sensitivity. Sensitivity to the seed still comes from SHAKE-256. Nudges still part the outputs
  within a few time units, somewhat later than in 2D, and an attacker still never chooses nearby
  initial conditions.
- Chaos. The accepted 3D orbits are less chaotic over the window than the 2D ones, 6 of 100 are
  regular, and none is broken. The derivation still can't tell regular from chaotic.
- Reproducibility. Repeats still match bit for bit on one machine, and nothing survives a change
  of tolerance or sample grid. The stall guard adds a dependency: REBOUND 5.2.1 can't run it.
- Cost. Faster than in 2D, and still about 1,400 times slower than SHAKE-256 with the orbit
  derived and 7,000 times slower counting the derivation, capped at 16,032 bytes.
- Failure modes. The two the 2D derivation had are absent from these samples: no accepted orbit
  is broken, and no derivation hangs. Neither check had to reject anything among the 952 survey
  candidates, and both catch the 2D failures from their recorded bodies.

The changes moved the costs, not the answer. Everything the dynamics provide is still matched by
SHAKE-256 at a small fraction of the cost, and the keystream is still tied to one exact
integration.

### Still open

- The escape detector's false alarms, now 6.0% of its rejections.
- The stall guard's gap: a run whose steps stay just above 1e-14 would crawl instead of stopping.
  No surveyed candidate proposed a step under 1e-11.
- Whether any keystream matches on another machine, operating system, NumPy release or later
  REBOUND release. REBOUND 5.2.1 can't run the code at all.

## Keyed derivation

Results: `results/keyed_spreads.json`.

    uv run python scripts/keyed_spreads.py      # results/keyed_spreads.json

Keyed derivation makes a secret orbit from a public system anyone can see. SHAKE-256 of a secret
key, a nonce and a counter offsets each of the 18 position and velocity values by up to the spread
either way, the result is recentered, and the candidate goes through the checks a seed's candidate
does, with the next counter after a rejection. The ciphertext carries the nonce, the spread and the
public system, so only the key is secret.

The script took 11 public systems, the figure eight, the six demo systems and four random accepted
configs, and 24 candidates for each at every power of ten from 1e-12 to 1e-1, from one fixed key
and the zero nonce: 264 candidates per spread. Each candidate went through the checks once instead
of being derived, so every candidate counts. Separation is the phase space distance from the public
run, and the last column is the largest share of one candidate's 21 state values that start the
window within 2^-32 of the public run's, a difference that sits entirely inside the 8 low bits the
raw extractor keeps at 40 fraction bits.

| spread | rejected | candidates per derivation | median separation at t = 10 | at t = 60 | parted past 0.1 in the window | values within 2^-32 at t = 10 |
| --- | --- | --- | --- | --- | --- | --- |
| 1e-12 | 17.8% | 1.22 | 9.3e-10 | 0.38 | 81% | all |
| 1e-11 | 18.6% | 1.23 | 7.6e-9 | 1.6 | 78% | all |
| 1e-10 | 22.3% | 1.29 | 6.9e-8 | 3.5 | 86% | 12 of 21 |
| 1e-9 | 34.5% | 1.53 | 4.6e-7 | 4.0 | 86% | 5 of 21 |
| 1e-8 | 32.6% | 1.48 | 5.4e-6 | 3.8 | 87% | 1 of 21 |
| 1e-7 | 40.9% | 1.69 | 5.3e-5 | 4.5 | 85% | none |
| 1e-6 | 34.8% | 1.53 | 3.8e-4 | 4.2 | 86% | none |
| 1e-5 | 46.2% | 1.86 | 4.5e-3 | 4.3 | 83% | none |
| 1e-4 | 43.2% | 1.76 | 0.032 | 4.4 | 86% | none |
| 1e-3 | 55.3% | 2.24 | 0.48 | 4.8 | 100% | none |
| 1e-2 | 54.5% | 2.20 | 2.3 | 4.3 | 100% | none |
| 1e-1 | 58.0% | 2.38 | 3.1 | 4.9 | 100% | none |

- The separation check. Keyed derivation at first rejected a candidate whose quantized state
  matched the public run's at any sample, since that sample's keystream block would then be one
  anyone can compute from the public system. It never fired: no candidate at any spread matched
  the public run at a single sample (`unseparated`, 0 of 3,168). The whole-sample comparison misses
  closeness inside a sample, which the last column shows. Up to 1e-8 some candidates start values
  within 2^-32 of the public run's, every value at 1e-12 and 1e-11, and from 1e-7 up none does. So
  the check was dropped for a minimum spread of 1e-7, the smallest spread at which no measured
  candidate started any value that close.
- The 1e-6 default. At 1e-6 the keyed orbit starts the window a median 3.8e-4 from the public one
  and parts past 0.1, about what the orbit view shows as two trails, during the window in 86% of
  accepted candidates. From 1e-3 up every accepted candidate parts past 0.1, but the median
  separation is already about 0.5 or more when the window opens, so the two orbits start apart
  instead of parting on screen. Of the spreads from the minimum up, 1e-6 had the fewest rejections, 34.8% and 1.53
  candidates per derivation. With 264 candidates per spread, differences of a few points in the
  rejection rate are within chance.
- At 1e-12, 13 of the figure eight's 24 candidates stalled. No other system stalled at any spread,
  and why these did wasn't looked into.

## Public keys from the orbits

Keyed derivation needs both sides to hold the same key already. Public-key encryption would let
anyone encrypt to a recipient who has only published something. The orbits can't provide that, for
a structural reason, and the most natural construction fails when measured.

A public-key scheme needs a trapdoor: an operation anyone can compute but nobody can undo without
an extra secret that only the key's owner holds. An orbit has nothing like it. The dynamics, the
integrator and the public system are all public, and the only secrets are where a run starts and
how long it runs. The parties have to reproduce their runs exactly for any scheme to work, and
whatever reproduces an orbit for them reproduces it for anyone, so an attacker can run the public
system, search it, and compute everything the parties compute. Chaos makes a slightly wrong run
useless, but the parties need exact runs too, so it costs an attacker nothing the parties don't
also pay.

### A key exchange from the flow

Results: `results/flow_exchange.json`.

    uv run python scripts/flow_exchange.py      # results/flow_exchange.json

Running a system for a and then for b ends where running it for a + b does. Everyone starts from a
public system. Alice runs it for a secret time a and publishes the state, Bob does the same for b,
and each runs the state the other published for their own time, so on paper both end at the state
at a + b and share it. Public-key encryption from Chebyshev maps (Kocarev and Tasev, "Public-key
encryption based on Chebyshev maps", ISCAS 2003) rests on the same kind of composition, T_r(T_s(x))
= T_rs(x). Bergamo, D'Arco, De Santis and Kocarev ("Security of public-key cryptosystems based on
Chebyshev polynomials", IEEE Transactions on Circuits and Systems I 52(7), 2005) gave an attack that
recovers the plaintext from a ciphertext and also breaks a Diffie-Hellman-like key agreement built
on the same principles.

The public systems were the app's starting systems that pass the public checks: the figure eight
and the six demo systems. The Pythagorean problem is refused, for a body leaving. The totals a + b
run from 0.5 to 60, the end of the window the public checks cover, split four ways each by
SHAKE-256, 280 exchanges in all. Published states are full doubles, the most favorable case. Each
run is one integrate call, made through REBOUND directly, because `run()` reports a run whose exact
finish lands an ulp off a short target as a stall (the results file's note says when).

Alice and Bob never ended on the same state: the gap between their final states was above zero in
all 280 exchanges. How far apart they ended, by total, with the median shared bits being the finest
grid on which all 21 state values quantize alike, and a single run straight to a + b for comparison:

| a + b | median gap | largest gap | median gap, one run to a + b against Alice's | 40-bit states matching, of 28 | first keystream block matching, of 28 | median shared bits |
| --- | --- | --- | --- | --- | --- | --- |
| 0.5 | 2.3e-16 | 2.6e-14 | 1.8e-16 | 28 | 9 | 48 |
| 1 | 2.9e-16 | 4.2e-12 | 3.1e-16 | 24 | 10 | 47.5 |
| 2 | 1.3e-14 | 3.3e-13 | 5.3e-15 | 26 | 4 | 43 |
| 5 | 2.1e-14 | 1.2e-11 | 2.9e-14 | 22 | 6 | 43 |
| 10 | 7.8e-14 | 3.7e-11 | 7.4e-14 | 14 | 4 | 39.5 |
| 20 | 1.5e-12 | 1.1e-10 | 1.4e-12 | 5 | 5 | 36 |
| 30 | 8.4e-10 | 7.0e-9 | 3.9e-11 | 5 | 2 | 27.5 |
| 40 | 8.7e-9 | 4.6e-6 | 4.2e-11 | 2 | 3 | 23.5 |
| 50 | 2.6e-8 | 5.1e-2 | 1.8e-10 | 3 | 1 | 20 |
| 60 | 6.8e-8 | 5.9 | 4.9e-9 | 0 | 0 | 20 |

- The gap grows with a + b as chaos predicts. Fitted from a + b = 5 up, the median gap grows by a
  factor of e every 1.8 to 5.3 time units on the six demo systems, and by 60 one of them has parted
  completely, with gaps up to 5.9. On the regular figure eight it reaches only 5.8e-13 by 60
  (`agreement_by_system`).
- Short exchanges often agree after quantizing, which the plain expectation misses. Up to a + b =
  5 the gap is at rounding size, and the 40-bit quantized states matched in 100 of 112 exchanges,
  all 28 at a + b = 0.5. They still fail by chance, whenever some value lands on either side of a
  grid line, and the failures grow with a + b until none match at 60. Taking the final state as
  initial conditions for the keystream fares worse, because the 10 time unit warm-up grows the gap
  again: the first 32 keystream bytes matched in 44 of 280 exchanges, and in 9 of 28 even at 0.5.
- So the honest parties can't count on agreeing. Agreeing reliably would need some error correction
  over the quantized state, which wasn't tried.

The eavesdropper knows the public system, Alice's published state, how a run is made, and that a
is at most 60. She records every IAS15 step of one run over that range, and for the steps closest
to Alice's published positions she bisects between the neighboring steps with fresh runs from the
public system, by which side of the published positions each run ends on, down to two adjacent
doubles, stopping at a run that ends exactly on the published state.

- In all 70 searches, one for each system and total, she found a itself, the same double, and her
  run ended on Alice's published state bit for bit. Running Bob's published state for that time is
  exactly what Alice does, so her key equaled Alice's bit for bit in all 70. Bob's equaled Alice's
  in none (`eavesdropper`).
- A search took a median of 49 runs and 0.069 s, against 0.0012 s for the run that made Alice's
  published state, and 4.7 s at the longest. The demo systems needed one pass each (longest 0.98
  s). The figure eight comes back near each of its states once a period, so up to 9 passes were
  tried before the exact one. The recorded run took 0.013 s to 0.046 s per system. Each halving is
  one run, so the search costs about as many runs as it takes to narrow a step down to adjacent
  doubles.

Both failures show, and the second is complete: the eavesdropper does better than Bob. Neither is a
matter of tuning. The first comes from asking two different computations to agree exactly, and the
second from the computation being public. A public-key layer has to come from conventional
cryptography, and then its security is that cryptography's, not the orbits'.
