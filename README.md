# SageMathMAS: step-by-step SageMath tutorials from a math question

SageMathMAS is a CrewAI multi-agent system that takes a math question and writes a SageMath Jupyter tutorial (`.ipynb`) with all outputs already computed. It is built for students, and it teaches instead of only answering, because relying on AI for direct answers has been shown to harm learning. Each lesson states its goals, builds intuition with an analogy, walks through every step, draws a picture and ends with a summary.

## The idea in one analogy

Think of a small team that writes a textbook chapter.

| Role in the analogy | Agent | What it really does |
|---|---|---|
| Translator | Mathematical Modeler | Turns the question into a precise specification and a sealed claim that states what a correct answer must satisfy (not the answer itself) |
| Lesson planner | Pedagogical Architect | Plans objectives, analogy, steps, figure and summary for this student |
| Author | Cell Writer | Writes the notebook: explanations paired with SageMath code |
| Lab tester | Evaluator | Reviews the results of running the code on a real Sage kernel and gives exact fixes |
| Editor | Narrative Reviser | Rewrites only the text cells that the teacher-reviewer flagged |
| Teacher-reviewer | Validator | Scores the lesson text on 9 teaching dimensions |
| Notary | Verifier (`verifier/`) | Checks `FINAL_ANSWER` against the sealed claim |

**Where the analogy breaks.** A real team consists of different people with different knowledge. Here the six agents are the same LLM with different instructions, so they can share the same mistakes. The notary is not an LLM at all: it is ordinary code that runs checks in Sage.

## How it works

```mermaid
flowchart TD
    Q["Question"] --> M["Mathematical Modeler"]
    M --> A["Pedagogical Architect"]
    A --> W["Cell Writer"]
    W --> T["Technical loop: run on SageMathCell, structure checks, verifier, Evaluator"]
    T -- "fail (at most 3 attempts)" --> W
    T -- "still failing" --> X["Rejected"]
    T -- "pass" --> V["Pedagogical loop: Validator"]
    V -- "fail (at most 2 reviews)" --> R["Narrative Reviser"]
    R --> V
    V -- "pass" --> N["Tutorial notebook"]
    V -- "still failing" --> X
```

A rejected run still leaves the last notebook on disk, so always read the status printed at the end.

## The process as formulas

**Audience**

The audience is fixed: a university student, with explanations that are easy to understand, written in English. It is the `AUDIENCE` constant in `main.py`.

**Pipeline**

$$\text{nb} = V\big(E(W(A(M(q))))\big)$$

Here $q$ is the question, $M$ the Modeler, $A$ the Architect, $W$ the Cell Writer, $E$ the technical stage (Evaluator and automatic checks), $V$ the pedagogical stage (Validator and Narrative Reviser) and $\text{nb}$ the notebook.

**Loop limits**

$$t \le T_{\max}=3, \qquad k \le P_{\max}=2$$

The notebook gets at most 3 technical attempts $t$ and at most 2 pedagogical reviews $k$.

**Sealed claim**

$$h=\mathrm{SHA256}(\mathrm{canon}(c))$$

The claim $c$ is written as canonical JSON (sorted keys, no extra spaces, without the hash field) and hashed, so any later change to the claim is detected.

**Verifier belief.** For each required property, the verifier starts from the prior $\pi = 0.5$ and multiplies the odds once for every check $i$ that reaches a decision:

$$O = \frac{\pi}{1-\pi}\prod_i L_i, \qquad L_i = \begin{cases} \dfrac{1-\mathrm{fn}_i}{\mathrm{fp}_i} & \text{check passes} \cr \dfrac{\mathrm{fn}_i}{1-\mathrm{fp}_i} & \text{check fails} \end{cases}, \qquad P_{\text{prop}} = \frac{O}{1+O}$$

Every passing check raises the belief and every failing check lowers it, according to the false-positive rate $\mathrm{fp}$ and false-negative rate $\mathrm{fn}$ of that checker; a check that cannot decide changes nothing.

$$P = \prod_{\text{required properties}} P_{\text{prop}}$$

The answer is only as believable as all its required properties together; a proof (a "certain" check) sets that property to exactly 1 or 0.

$$\text{verdict} = \begin{cases} \text{incorrect} & \text{any certain fail, or } P \le 0.01 \cr \text{verified} & P \ge 0.99 \cr \text{unverifiable} & \text{otherwise} \end{cases}$$

The verifier says "verified" or "incorrect" only when the evidence is strong, and otherwise admits that it does not know. It can also report a format error, an execution error or a tampered claim before any of this.

## Example

$$\left|\frac{3-4x}{7}\right| > 3+2x$$

![Both sides of the inequality; the solution region x < -1 is shaded](docs/img/problem_inequality.png)

The answer is $x<-1$: left of the single intersection point $(-1, 1)$, the blue V-shaped graph lies above the red line.

Example tutorial: [`docs/example/abs_inequality_tutorial.ipynb`](docs/example/abs_inequality_tutorial.ipynb). Open it on GitHub: all outputs and figures are already inside, no Sage install needed.

## How sure is the answer?

![Posterior probability rises with each independent passing check](docs/img/verifier_posterior.png)

Starting at 0.5, one passing check gives about 0.94 (not yet enough), and two give about 0.996, which crosses the 0.99 "verified" line. The error rates in `verifier/calibration.json` are currently uncalibrated defaults ($\mathrm{fp}=0.05$, $\mathrm{fn}=0.2$), and the checks are assumed independent, so read these numbers as a scoring rule rather than measured probabilities.

The figures are regenerated with `python docs/make_figures.py` (needs network).

## Quick start

1. Create the environment and install the dependencies.

   ```bash
   conda create -n pre-thesis python=3.12
   conda activate pre-thesis
   pip install -r requirements.txt
   ```

2. Set the environment variables `OPENAI_API_KEY` and `OPENAI_MODEL` (a `.env` file also works). The pipeline uses OpenAI only; the thesis runs used the model `gpt-6-luna`.

3. Run the pipeline. The question is `DEFAULT_QUESTION` near the top of `main.py`. The result is written to `output_tutorial.ipynb` in the current folder.

   ```bash
   python main.py
   ```

4. Run the tests.

   ```bash
   pytest -m "not sagecell"   # offline
   pytest -m sagecell         # needs network
   ```

Your question and the generated code are sent to OpenAI and to the public SageMathCell server, so do not put private information in them.

## Repository map

| Path | Contents |
|---|---|
| `main.py` | Agents, prompts, tools, structure checks and the two review loops |
| `sagecell_client.py` | Runs code on the public SageMathCell server |
| `verifier/` | Sealed claims, checkers per problem kind, and the Bayesian aggregation |
| `math_verifier.py` | Earlier verifier, now only used by tests |
| `evaluation/baseline.py` | Single LLM call baseline to compare against |
| `evaluation/judge.py` | LLM rubric that scores lesson quality |
| `evaluation/grade_tolerant.py` | Grades answers against reference answers (strict comparison, then form-tolerant regrade) |
| `evaluation/run_batch.py` | Runs the pipeline or baseline on many problems |
| `evaluation/clean_data.py`, `evaluation/sample_data.py` | Prepare and sample the problem set |
| `tests/` | Pytest suite |
| `docs/` | Figures and the [evaluation of the workflow](docs/EVALUATION.md) |
