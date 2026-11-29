| solver | 5×5 solved | 7×7 solved | 10×10 solved | 5×5 median time* | 7×7 median time* | 10×10 median time* |
|---|---|---|---|---|---|---|
| DFS | 20/20 | 20/20 | 18/20 | 0.001s | 0.006s | 0.118s |
| CSP bt | 20/20 | 20/20 | 18/20 | 0.001s | 0.004s | 0.088s |
| CSP fc | 20/20 | 20/20 | 17/20 | 0.001s | 0.002s | 0.025s |
| CSP prop | 20/20 | 20/20 | 19/20 | 0.000s | 0.001s | 0.010s |
| CSP full | 20/20 | 20/20 | 20/20 | 0.000s | 0.001s | 0.001s |
| z3 (cut all) | 20/20 | 20/20 | 20/20 | 0.022s | 0.040s | 0.089s |
| z3 (cut one) | 20/20 | 20/20 | 20/20 | 0.022s | 0.052s | 0.117s |
| SA cell-flip | 20/20 | 18/20 | 1/20 | 0.182s | 1.137s | 4.859s |
| SA edge-flip | 13/20 | 0/20 | 0/20 | 5.342s | timeout | timeout |

\* median over solved runs only

wrong answers: 0 · unsat answers: 0 (every dataset puzzle has exactly one answer, so both should be 0)
