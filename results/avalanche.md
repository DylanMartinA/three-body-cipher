# Avalanche summary

Seed flips go through SHAKE-256 before the simulation starts, so their row measures the hash. Nudges go straight into the derived initial conditions, so their rows measure the dynamics and the integration. Identical bytes count from the start of the keystream window (t = 10); the last column samples the same runs from t = 0 instead. A random pair of streams differs in half its bits.

The 1 ulp nudge left the whole window unchanged in 3 of 100 configs, where one ulp of x was 3.5e-18, 8.7e-19, 1.1e-19 against a median of 5.6e-17.

| change | measures | raw identical bytes, median (max) | raw bits differing, median (min) | hashed identical bytes, median (max) | hashed bits differing, median (min) | time to part from t = 0, median (max) |
| --- | --- | --- | --- | --- | --- | --- |
| one seed bit (160 pairs) | SHAKE-256 | 0 (1) | 0.500 (0.495) | 0 (1) | 0.500 (0.496) | n/a |
| 1 ulp on x (100 configs) | dynamics | 1.5 (10521) | 0.454 (0.000) | 0 (16032) | 0.499 (0.000) | 1.8 (8.8) |
| 1e-15 on x (100 configs) | dynamics | 0 (744) | 0.467 (0.021) | 0 (1120) | 0.500 (0.316) | 1.5 (5.8) |
| 1e-14 on x (100 configs) | dynamics | 0 (77) | 0.481 (0.132) | 0 (96) | 0.500 (0.474) | 0.8 (3.4) |
| 1e-13 on x (100 configs) | dynamics | 0 (7) | 0.496 (0.296) | 0 (0) | 0.500 (0.496) | 0.2 (1.2) |
| 1e-12 on x (100 configs) | dynamics | 0 (1) | 0.499 (0.418) | 0 (0) | 0.500 (0.496) | 0 (0) |
| 1e-10 on x (100 configs) | dynamics | 0 (0) | 0.500 (0.497) | 0 (0) | 0.500 (0.497) | 0 (0) |
| 1e-08 on x (100 configs) | dynamics | 0 (0) | 0.500 (0.496) | 0 (0) | 0.500 (0.497) | 0 (0) |
