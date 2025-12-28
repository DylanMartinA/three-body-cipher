# Avalanche summary

Seed flips go through SHAKE-256 before the simulation starts, so their row measures the hash. Nudges go straight into the derived initial conditions, so their rows measure the dynamics and the integration. Identical bytes count from the start of the keystream window (t = 10); the last column samples the same runs from t = 0 instead. A random pair of streams differs in half its bits.

The 1 ulp nudge left the whole window unchanged in 1 of 100 configs, where one ulp of x was 1.7e-18 against a median of 5.6e-17.

| change | measures | raw identical bytes, median (max) | raw bits differing, median (min) | hashed identical bytes, median (max) | hashed bits differing, median (min) | time to part from t = 0, median (max) |
| --- | --- | --- | --- | --- | --- | --- |
| one seed bit (160 pairs) | SHAKE-256 | 0 (1) | 0.500 (0.494) | 0 (0) | 0.500 (0.496) | n/a |
| 1 ulp on x (100 configs) | dynamics | 0 (7515) | 0.499 (0.000) | 0 (16032) | 0.500 (0.000) | 0.8 (3) |
| 1e-15 on x (100 configs) | dynamics | 0 (14) | 0.499 (0.365) | 0 (1) | 0.500 (0.478) | 0.65 (2.9) |
| 1e-14 on x (100 configs) | dynamics | 0 (7) | 0.499 (0.378) | 0 (0) | 0.500 (0.494) | 0.5 (1.8) |
| 1e-13 on x (100 configs) | dynamics | 0 (3) | 0.500 (0.416) | 0 (0) | 0.500 (0.497) | 0.1 (0.6) |
| 1e-12 on x (100 configs) | dynamics | 0 (1) | 0.499 (0.430) | 0 (0) | 0.500 (0.496) | 0 (0) |
| 1e-10 on x (100 configs) | dynamics | 0 (1) | 0.499 (0.491) | 0 (1) | 0.500 (0.497) | 0 (0) |
| 1e-08 on x (100 configs) | dynamics | 0 (1) | 0.500 (0.464) | 0 (1) | 0.500 (0.496) | 0 (0) |
