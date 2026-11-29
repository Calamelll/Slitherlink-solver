| solver | 5×5 solved | 7×7 solved | 10×10 solved | 5×5 median time* | 7×7 median time* | 10×10 median time* |
|---|---|---|---|---|---|---|
| SA cell-flip | 10/10 | 8/10 | 0/10 | 0.188s | 2.362s | timeout |
| sa:beta=0.5 | 10/10 | 10/10 | 1/10 | 0.222s | 4.771s | 3.019s |
| sa:beta=1 | 10/10 | 10/10 | 0/10 | 0.059s | 1.508s | timeout |
| sa:beta=4 | 10/10 | 9/10 | 0/10 | 0.248s | 2.854s | timeout |

\* median over solved runs only

wrong answers: 0 · unsat answers: 0 (every dataset puzzle has exactly one answer, so both should be 0)
