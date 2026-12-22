# Results

Reference condition: P

- P: out/test150/full_v6/P
- B: out/test150/full_v6/B
- SD: out/test150/full_v6/SD
- A: out/test150/full_v6/A

## Correctness

Descriptive numbers from one run per problem, no significance tests. Correct means every blank passed the SageCell grader; blank_accuracy is the share of blanks that passed.

| condition | n | correct | accuracy | blank_accuracy | unparsed_blanks | notebook_crashed |
|---|---|---|---|---|---|---|
| P | 150 | 142 | 0.947 | 0.974 | 0 | 1 |
| B | 150 | 117 | 0.780 | 0.662 | 0 | 25 |
| SD | 150 | 141 | 0.940 | 0.970 | 1 | 2 |
| A | 150 | 101 | 0.673 | 0.735 | 0 | 41 |

| comparison | n | both_correct | ref_only | other_only | both_wrong |
|---|---|---|---|---|---|
| P vs B | 150 | 115 | 27 | 2 | 6 |
| P vs SD | 150 | 137 | 5 | 4 | 4 |
| P vs A | 150 | 99 | 43 | 2 | 6 |

## Judge scores

Criterion scores are averaged over judges, then over lessons; overall is the mean of the criteria. judge_by_judge shows whether the ranking holds for each judge; within_1 is the share of lessons where the judges' scores differ by at most 1.

| condition | n | purpose | intuition | explanation | level_fit | visualization | math_presentation | summary | consistency | overall |
|---|---|---|---|---|---|---|---|---|---|---|
| P | 150 | 4.931 | 4.396 | 4.460 | 4.924 | 4.544 | 4.602 | 4.998 | 4.791 | 4.706 |
| B | 150 | 4.951 | 4.322 | 4.258 | 4.789 | 4.189 | 4.669 | 4.844 | 4.384 | 4.551 |
| SD | 150 | 4.938 | 4.291 | 4.333 | 4.858 | 4.449 | 4.713 | 4.898 | 4.716 | 4.649 |
| A | 150 | 4.933 | 4.358 | 4.436 | 4.873 | 4.098 | 4.467 | 4.967 | 4.229 | 4.545 |

| condition | grok | nemotron | qwen | all |
|---|---|---|---|---|
| P | 4.676 | 4.958 | 4.483 | 4.706 |
| B | 4.526 | 4.828 | 4.298 | 4.551 |
| SD | 4.621 | 4.910 | 4.418 | 4.649 |
| A | 4.473 | 4.864 | 4.298 | 4.545 |

| criterion | lessons | judges | within_1 |
|---|---|---|---|
| purpose | 600 | 3 | 1.000 |
| intuition | 600 | 3 | 0.870 |
| explanation | 600 | 3 | 0.928 |
| level_fit | 600 | 3 | 0.997 |
| visualization | 600 | 3 | 0.845 |
| math_presentation | 600 | 3 | 0.893 |
| summary | 600 | 3 | 0.983 |
| consistency | 600 | 3 | 0.875 |
| overall | 600 | 3 | 0.962 |

## Efficiency and process

structure_pass_rate reruns main_v4.check_structure on each notebook; '-' for baseline conditions, whose notebooks carry no cell roles.

| condition | runs | tokens_median | tokens_q1 | tokens_q3 | llm_calls_median | llm_calls_q1 | llm_calls_q3 | wall_s_median | wall_s_q1 | wall_s_q3 | tech_iterations_median | tech_iterations_q1 | tech_iterations_q3 | ped_iterations_median | ped_iterations_q1 | ped_iterations_q3 | rejected_rate | tokens_per_correct | structure_pass_rate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P | 150 | 66973.000 | 49681.250 | 83949.250 | 16.000 | 14.000 | 18.750 | 230.650 | 181.900 | 292.800 | 2.000 | 1.000 | 3.000 | 2.000 | 1.000 | 2.000 | 0.293 | 73550.317 | 0.960 |
| B | 150 | 8255.000 | 7418.500 | 9163.000 | 1.000 | 1.000 | 1.000 | 104.000 | 83.500 | 155.950 | - | - | - | - | - | - | 0.273 | 10900.162 | - |
| SD | 150 | 8711.500 | 7435.000 | 11768.750 | 1.000 | 1.000 | 1.750 | 108.300 | 84.150 | 178.725 | - | - | - | - | - | - | 0.033 | 11894.355 | 0.000 |
| A | 150 | 25622.500 | 23415.500 | 28064.750 | 7.000 | 6.000 | 7.000 | 117.350 | 98.625 | 136.175 | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.573 | 41060.871 | 0.587 |

## Verifier confusion

Verifier verdict against the SageCell grade; a verifier pass is 'verified'.

| condition | verifier | correct | wrong |
|---|---|---|---|
| P | execution_error | 0 | 1 |
| P | format_error | 14 | 0 |
| P | incorrect | 2 | 1 |
| P | unverifiable | 98 | 5 |
| P | verified | 28 | 1 |
| B | execution_error | 0 | 12 |
| B | format_error | 12 | 0 |
| B | incorrect | 1 | 1 |
| B | unverifiable | 82 | 19 |
| B | verified | 22 | 1 |
| SD | execution_error | 0 | 2 |
| SD | incorrect | 2 | 1 |
| SD | unverifiable | 99 | 6 |
| SD | verified | 40 | 0 |
| A | execution_error | 2 | 11 |
| A | format_error | 3 | 0 |
| A | incorrect | 2 | 0 |
| A | unverifiable | 83 | 38 |
| A | verified | 11 | 0 |

## Accuracy by subject

| subject | P | B | SD | A |
|---|---|---|---|---|
| Calculus_-_multivariable | 0.927 (41) | 0.756 (41) | 0.951 (41) | 0.732 (41) |
| Calculus_-_single_variable | 0.934 (61) | 0.820 (61) | 0.934 (61) | 0.689 (61) |
| Differential_equations | 0.947 (19) | 0.684 (19) | 0.895 (19) | 0.632 (19) |
| Linear_algebra | 1.000 (29) | 0.793 (29) | 0.966 (29) | 0.586 (29) |

## Figures

Skipped: matplotlib is not in requirements.txt.
