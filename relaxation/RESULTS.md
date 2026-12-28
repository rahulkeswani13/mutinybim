# Under-relaxation trial on the 90,000-cell baseline

Both cases restart the original 150/150 CFM room at iteration 3000. Only the relaxation factors differ. Control uses p=0.3 and U, k, epsilon=0.7. Damped uses p=0.2 and U, k, epsilon=0.4. Assess iterations 3501–4000 against the original criteria. Compare probe means with 3001–3500. The case_meta.json files describe the source checkpoint.

## Control 

Iteration 3500 — corridor 100.01542 CFM, net outward 0.01542 CFM. Flux check passed = True.

Iteration 4000 — corridor 99.99671 CFM, net outward -0.00329 CFM. Flux check passed = True.

Peak initial residuals over the last 500 iterations (0/6 pass)

Ux 0.007918, Uy 0.0061161, Uz 0.0053889, p 0.05943, k 0.0097726, epsilon 0.02784

| Probe | Speed range | Std dev | Mean drift | Pass |
|---|---:|---:|---:|---|
| P1 | 0.10266 | 0.02739 | 0.02024 | False |
| P2 | 0.04542 | 0.01012 | 0.00045 | False |
| P3 | 0.02852 | 0.00924 | 0.01383 | False |
| P4 | 0.10907 | 0.02609 | 0.02169 | False |
| P5 | 0.03230 | 0.01061 | 0.01867 | False |
| P6 | 0.02079 | 0.00447 | 0.00376 | False |
| P7 | 0.02628 | 0.00610 | 0.03035 | False |
| P8 | 0.01808 | 0.00471 | 0.00089 | False |

All speed values in m/s. 0/8 probes pass.

## Damped 

Iteration 3500 — corridor 100.00071 CFM, net outward 0.00071 CFM. Flux check passed = True.

Iteration 4000 — corridor 99.99971 CFM, net outward -0.00029 CFM. Flux check passed = True.

Peak initial residuals over the last 500 iterations (3/6 pass)

Ux 0.0012457, Uy 0.00087717, Uz 0.00080972, p 0.011293, k 0.00087641, epsilon 0.0018998

| Probe | Speed range | Std dev | Mean drift | Pass |
|---|---:|---:|---:|---|
| P1 | 0.05986 | 0.01759 | 0.02844 | False |
| P2 | 0.02482 | 0.00781 | 0.01186 | False |
| P3 | 0.00350 | 0.00081 | 0.00360 | True |
| P4 | 0.06114 | 0.01589 | 0.03098 | False |
| P5 | 0.00547 | 0.00141 | 0.00609 | False |
| P6 | 0.01226 | 0.00383 | 0.00663 | False |
| P7 | 0.05247 | 0.01509 | 0.02426 | False |
| P8 | 0.02477 | 0.00756 | 0.00513 | False |

All speed values in m/s. 1/8 probes pass.

## Interpretation

Both cases conserved airflow. Stronger damping reduced the final 500-iteration speed range at six of eight probes, but P7 and P8 worsened. Only P3 passed all speed checks. The pressure residual still exceeded 0.001. Smaller numerical steps can slow the evolution of the solution, so this comparison does not establish convergence or physical accuracy.
