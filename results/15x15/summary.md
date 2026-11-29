| solver | 15×15 solved | 15×15 median time* |
|---|---|---|
| DFS | 1/10 | 10.485s |
| CSP bt | 2/10 | 5.933s |
| CSP fc | 3/10 | 0.263s |
| CSP prop | 3/10 | 0.007s |
| CSP full | 10/10 | 0.015s |
| z3 (cut all) | 10/10 | 0.288s |
| z3 (cut one) | 10/10 | 0.410s |
| SA cell-flip | 0/10 | timeout |
| SA edge-flip | 0/10 | timeout |

\* median over solved runs only

wrong answers: 0 · unsat answers: 0 (every dataset puzzle has exactly one answer, so both should be 0)
