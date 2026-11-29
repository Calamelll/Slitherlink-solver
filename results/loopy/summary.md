| solver | 5×5 solved | 7×7 solved | 10×10 solved | 5×5 median time* | 7×7 median time* | 10×10 median time* |
|---|---|---|---|---|---|---|
| DFS | 20/20 | 20/20 | 18/20 | 0.002s | 0.019s | 0.848s |
| CSP bt | 20/20 | 20/20 | 18/20 | 0.003s | 0.010s | 0.346s |
| CSP fc | 20/20 | 20/20 | 19/20 | 0.001s | 0.005s | 0.112s |
| CSP prop | 20/20 | 20/20 | 19/20 | 0.001s | 0.003s | 0.086s |
| CSP full | 20/20 | 20/20 | 20/20 | 0.001s | 0.002s | 0.027s |
| z3 (cut all) | 20/20 | 20/20 | 20/20 | 0.027s | 0.046s | 0.116s |
| z3 (cut one) | 20/20 | 20/20 | 20/20 | 0.028s | 0.041s | 0.110s |
| SA cell-flip | 20/20 | 18/20 | 0/20 | 0.181s | 4.525s | timeout |
| SA edge-flip | 5/20 | 0/20 | 0/20 | 7.923s | timeout | timeout |

\* median over solved runs only

wrong answers: 0 · unsat answers: 0 (every dataset puzzle has exactly one answer, so both should be 0)
