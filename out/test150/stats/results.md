# Results

Reference condition: P

- P: out/test150/P
- B: out/test150/B
- SD: out/test150/SD
- A: out/test150/A

## Correctness

Descriptive numbers from one run per problem, no significance tests. Correct means every blank passed the SageCell grader; blank_accuracy is the share of blanks that passed.

| condition | n | correct | accuracy | blank_accuracy | unparsed_blanks | notebook_crashed |
|---|---|---|---|---|---|---|
| P | 150 | 123 | 0.820 | 0.899 | 4 | 2 |
| B | 150 | 107 | 0.713 | 0.815 | 5 | 18 |
| SD | 150 | 128 | 0.853 | 0.931 | 3 | 1 |
| A | 150 | 89 | 0.593 | 0.520 | 2 | 43 |

| comparison | n | both_correct | ref_only | other_only | both_wrong |
|---|---|---|---|---|---|
| P vs B | 150 | 102 | 21 | 5 | 22 |
| P vs SD | 150 | 119 | 4 | 9 | 18 |
| P vs A | 150 | 85 | 38 | 4 | 23 |

## Judge scores

Criterion scores are averaged over judges, then over lessons; overall is the mean of the criteria. judge_by_judge shows whether the ranking holds for each judge; within_1 is the share of lessons where the judges' scores differ by at most 1.

| condition | n | purpose | intuition | explanation | level_fit | visualization | math_presentation | summary | consistency | overall |
|---|---|---|---|---|---|---|---|---|---|---|
| P | 150 | 4.989 | 4.607 | 4.540 | 4.964 | 4.640 | 4.604 | 4.987 | 4.724 | 4.757 |
| B | 150 | 4.998 | 4.493 | 4.313 | 4.818 | 4.358 | 4.698 | 4.902 | 4.249 | 4.604 |
| SD | 150 | 4.996 | 4.447 | 4.342 | 4.836 | 4.676 | 4.709 | 4.940 | 4.820 | 4.721 |
| A | 150 | 5.000 | 4.529 | 4.531 | 4.889 | 4.184 | 4.438 | 4.996 | 4.231 | 4.600 |

| condition | grok | kimi | nemotron | all |
|---|---|---|---|---|
| P | 4.678 | 4.649 | 4.944 | 4.757 |
| B | 4.513 | 4.453 | 4.845 | 4.604 |
| SD | 4.654 | 4.562 | 4.945 | 4.721 |
| A | 4.514 | 4.401 | 4.884 | 4.600 |

| criterion | lessons | judges | within_1 |
|---|---|---|---|
| purpose | 600 | 3 | 1.000 |
| intuition | 600 | 3 | 0.920 |
| explanation | 600 | 3 | 0.900 |
| level_fit | 600 | 3 | 0.997 |
| visualization | 600 | 3 | 0.892 |
| math_presentation | 600 | 3 | 0.925 |
| summary | 600 | 3 | 0.997 |
| consistency | 600 | 3 | 0.883 |
| overall | 600 | 3 | 0.977 |

## Efficiency and process

structure_pass_rate reruns main_v4.check_structure on each notebook; '-' for baseline conditions, whose notebooks carry no cell roles.

| condition | runs | tokens_median | tokens_q1 | tokens_q3 | llm_calls_median | llm_calls_q1 | llm_calls_q3 | wall_s_median | wall_s_q1 | wall_s_q3 | tech_iterations_median | tech_iterations_q1 | tech_iterations_q3 | ped_iterations_median | ped_iterations_q1 | ped_iterations_q3 | rejected_rate | tokens_per_correct | structure_pass_rate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P | 150 | 61301.000 | 42307.750 | 71988.250 | 12.000 | 10.000 | 14.000 | 149.200 | 117.925 | 179.825 | 2.000 | 1.000 | 3.000 | 1.000 | 1.000 | 2.000 | 0.393 | 74863.667 | 0.947 |
| B | 150 | 7549.500 | 6995.000 | 8420.500 | 1.000 | 1.000 | 1.000 | 106.800 | 75.500 | 722.300 | - | - | - | - | - | - | 0.320 | 10994.776 | - |
| SD | 150 | 8352.500 | 7182.000 | 14039.750 | 1.000 | 1.000 | 2.000 | 218.550 | 99.625 | 1299.325 | - | - | - | - | - | - | 0.060 | 14075.961 | 0.000 |
| A | 150 | 22974.000 | 20969.250 | 25665.750 | 5.000 | 5.000 | 5.000 | 83.250 | 71.400 | 97.175 | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.680 | 42190.213 | 0.560 |

## Verifier confusion

Verifier verdict against the SageCell grade; a verifier pass is 'verified'.

| condition | verifier | correct | wrong |
|---|---|---|---|
| P | execution_error | 1 | 1 |
| P | format_error | 12 | 2 |
| P | incorrect | 6 | 0 |
| P | unverifiable | 56 | 17 |
| P | verified | 48 | 7 |
| B | execution_error | 0 | 10 |
| B | format_error | 16 | 3 |
| B | incorrect | 8 | 2 |
| B | unverifiable | 46 | 24 |
| B | verified | 37 | 4 |
| SD | execution_error | 0 | 1 |
| SD | format_error | 2 | 0 |
| SD | incorrect | 5 | 1 |
| SD | unverifiable | 62 | 16 |
| SD | verified | 59 | 4 |
| A | execution_error | 1 | 23 |
| A | format_error | 11 | 5 |
| A | incorrect | 8 | 2 |
| A | unverifiable | 38 | 29 |
| A | verified | 31 | 2 |

## Accuracy by subject

| subject | P | B | SD | A |
|---|---|---|---|---|
| Calculus_-_multivariable | 0.854 (41) | 0.683 (41) | 0.878 (41) | 0.634 (41) |
| Calculus_-_single_variable | 0.869 (61) | 0.803 (61) | 0.869 (61) | 0.672 (61) |
| Differential_equations | 0.684 (19) | 0.526 (19) | 0.737 (19) | 0.421 (19) |
| Linear_algebra | 0.759 (29) | 0.690 (29) | 0.862 (29) | 0.483 (29) |

## Figures

Skipped: matplotlib is not in requirements.txt.
