# Results

Reference condition: P

- P: out/batch/P
- B: out/batch/B
- A: out/batch/A

## Correctness

Descriptive numbers from one run per problem, no significance tests. Correct means every blank passed the SageCell grader; blank_accuracy is the share of blanks that passed.

| condition | n | correct | accuracy | blank_accuracy | unparsed_blanks | notebook_crashed |
|---|---|---|---|---|---|---|
| P | 100 | 96 | 0.960 | 0.962 | 0 | 0 |
| B | 100 | 89 | 0.890 | 0.834 | 1 | 8 |
| A | 100 | 80 | 0.800 | 0.850 | 0 | 12 |

| comparison | n | both_correct | ref_only | other_only | both_wrong |
|---|---|---|---|---|---|
| P vs B | 100 | 86 | 10 | 3 | 1 |
| P vs A | 100 | 78 | 18 | 2 | 2 |

## Judge scores

Criterion scores are averaged over judges, then over lessons; overall is the mean of the criteria. judge_by_judge shows whether the ranking holds for each judge; within_1 is the share of lessons where the judges' scores differ by at most 1.

| condition | n | purpose | intuition | explanation | level_fit | visualization | math_presentation | summary | consistency | overall |
|---|---|---|---|---|---|---|---|---|---|---|
| P | 100 | 4.990 | 4.607 | 4.557 | 4.957 | 4.637 | 4.537 | 4.987 | 4.680 | 4.744 |
| B | 100 | 5.000 | 4.487 | 4.510 | 4.977 | 4.657 | 4.563 | 4.973 | 4.813 | 4.747 |
| A | 100 | 4.997 | 4.527 | 4.523 | 4.887 | 4.507 | 4.413 | 4.997 | 4.590 | 4.680 |

| condition | grok | kimi | nemotron | all |
|---|---|---|---|---|
| P | 4.638 | 4.641 | 4.952 | 4.744 |
| B | 4.598 | 4.795 | 4.850 | 4.747 |
| A | 4.560 | 4.531 | 4.949 | 4.680 |

| criterion | lessons | judges | within_1 |
|---|---|---|---|
| purpose | 300 | 3 | 1.000 |
| intuition | 300 | 3 | 0.907 |
| explanation | 300 | 3 | 0.973 |
| level_fit | 300 | 3 | 0.997 |
| visualization | 300 | 3 | 0.927 |
| math_presentation | 300 | 3 | 0.857 |
| summary | 300 | 3 | 0.997 |
| consistency | 300 | 3 | 0.883 |
| overall | 300 | 3 | 0.987 |

## Efficiency and process

structure_pass_rate reruns main_v4.check_structure on each notebook; '-' for baseline conditions, whose notebooks carry no cell roles.

| condition | runs | tokens_median | tokens_q1 | tokens_q3 | llm_calls_median | llm_calls_q1 | llm_calls_q3 | wall_s_median | wall_s_q1 | wall_s_q3 | tech_iterations_median | tech_iterations_q1 | tech_iterations_q3 | ped_iterations_median | ped_iterations_q1 | ped_iterations_q3 | rejected_rate | tokens_per_correct | structure_pass_rate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P | 100 | 57627.000 | 39200.000 | 67314.000 | 11.000 | 9.000 | 13.000 | 159.100 | 126.500 | 194.600 | 2.000 | 1.000 | 3.000 | 1.000 | 1.000 | 2.000 | 0.430 | 57746.906 | 0.940 |
| B | 100 | 6145.500 | 5609.500 | 7101.000 | 1.000 | 1.000 | 1.000 | 102.450 | 84.450 | 145.600 | - | - | - | - | - | - | 0.190 | 7116.427 | - |
| A | 100 | 23273.500 | 20822.250 | 27103.250 | 5.000 | 5.000 | 5.000 | 105.550 | 90.425 | 118.850 | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.540 | 30611.362 | 0.690 |

## Verifier confusion

Verifier verdict against the SageCell grade; a verifier pass is 'verified'.

| condition | verifier | correct | wrong |
|---|---|---|---|
| P | execution_error | 2 | 0 |
| P | format_error | 4 | 0 |
| P | incorrect | 9 | 1 |
| P | unverifiable | 41 | 2 |
| P | verified | 40 | 1 |
| B | execution_error | 0 | 7 |
| B | format_error | 5 | 0 |
| B | incorrect | 6 | 0 |
| B | unverifiable | 40 | 3 |
| B | verified | 38 | 1 |
| A | execution_error | 1 | 7 |
| A | format_error | 7 | 0 |
| A | incorrect | 6 | 2 |
| A | unverifiable | 34 | 10 |
| A | verified | 32 | 1 |

## Accuracy by subject

| subject | P | B | A |
|---|---|---|---|
| Calculus_-_multivariable | 0.964 (28) | 0.929 (28) | 0.643 (28) |
| Calculus_-_single_variable | 0.976 (41) | 0.878 (41) | 0.902 (41) |
| Differential_equations | 1.000 (12) | 0.833 (12) | 0.667 (12) |
| Linear_algebra | 0.895 (19) | 0.895 (19) | 0.895 (19) |

## Figures

Skipped: matplotlib is not in requirements.txt.
