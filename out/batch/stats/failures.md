# Failures, final run (first attempt)

crashed: notebook stopped before the end, no answers captured. blank: an answer the grader could not parse. wrong: answer graded wrong. Wrong/blank tables list only the failed blanks.

| cond | not correct | crashed | blank | wrong |
|---|---|---|---|---|
| P | 4 | 0 | 0 | 4 |
| B | 11 | 8 | 1 | 2 |
| A | 20 | 12 | 0 | 8 |

## P

### Calculus_-_multivariable_0540 (P, wrong, 7/8 blanks ok)

Vector calculus. Notebook: `P/Calculus_-_multivariable_0540_v1/notebook.ipynb`

> Are the following statements true or false?
> [ANS] 1. If $\int_C \vec{F} \cdot d\vec{r} \not=0$ for some closed path $C$, then $\vec{F}$ is path dependent. [ANS] 2. If the vector fields $\vec{F}$ and $\vec{G}$ have $\int_C \vec{F} \cdot d\vec{r}=\int_C \vec{G} \cdot d\vec{r}$ for a particular path $C$, then $\vec{F}=\vec{G}$. [ANS] 3. The circulation of any vector field $\vec{F}$ around any closed curve $C$ is zero. [ANS] 4. If $\vec{F}$ is path-independent and $C$ is any closed curve, then $\int_C \vec{F} \cdot d\vec{r}=0$. [ANS] 5. If $\vec{F}=\nabla f$, then $\vec{F}$ is conservative. [ANS] 6. If $\int_C \vec{F} \cdot d\vec{r}=0$ for one particular closed path, then $\vec{F}$ is path-independent. [ANS] 7. $\int_C \vec{F} \cdot d\vec{r}=f(Q)-f(P)$ whenever $P$ and $Q$ are the endpoints of the curve $C$. [ANS] 8. If $\vec{F}$ is path-independent, then there is a potential function for $\vec{F}$.

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 7 | TF | `` False `` | `` True `` | wrong |

Other 7 blanks correct.

### Calculus_-_single_variable_0242 (P, wrong, 0/2 blanks ok)

Differentiation. Notebook: `P/Calculus_-_single_variable_0242_v1/notebook.ipynb`

> Find equations for two lines through the origin that are tangent to the ellipse 5x^{2}-160x+y^{2}+79=0 Enter the equation of the line with the smaller slope first. $y=$ [ANS]
> $y=$ [ANS]

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 1 | EX | `` -[sqrt(6005)*x]/[1*sqrt(79)] `` | `` -sqrt(6005/79) `` | wrong |
| 2 | EX | `` sqrt(6005)*x/[1*sqrt(79)] `` | `` sqrt(6005/79) `` | wrong |

### Linear_algebra_0070 (P, wrong, 1/2 blanks ok)

Systems of linear equations. Notebook: `P/Linear_algebra_0070_v1/notebook.ipynb`

> Find $a$ and $b$ such that \left\lbrack \begin{array}{r} 5 \\ 2 \\ 7 \end{array} \right\rbrack=a \left\lbrack \begin{array}{r} 1 \\ 1 \\ 2 \end{array} \right\rbrack+b \left\lbrack \begin{array}{r} 2 \\-1 \\ 1 \end{array} \right\rbrack. $a=$ [ANS]
> $b=$ [ANS]

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 1 | NV | `` 3 `` | `` 0 `` | wrong |

Other 1 blanks correct.

### Linear_algebra_0244 (P, wrong, 6/16 blanks ok)

Matrix factorizations. Notebook: `P/Linear_algebra_0244_v1/notebook.ipynb`

> Consider the multiplication operator $L_A:\mathbb{R}^4\to\mathbb{R}^4$ where A=\left[\begin{array}{cccc}-1 &-1 &1 &-5\cr-1 &0 &-1 &4\cr 0 &0 &-1 &0\cr 1 &1 &1 &2 \end{array}\right]. Find a matrix $B$ whose row space is smallest $L_A$-invariant subspace that contains the vector $\left(1,-1,0,0\right)$. $B=$ \begin {array}{cccc} [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \end{array}

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 7 | NV | `` 0 `` | `` 2 `` | wrong |
| 8 | NV | `` 0 `` | `` -9 `` | wrong |
| 9 | NV | `` 1 `` | `` -8 `` | wrong |
| 10 | NV | `` 0 `` | `` -9 `` | wrong |
| 11 | NV | `` 0 `` | `` -10 `` | wrong |
| 12 | NV | `` -1 `` | `` -22 `` | wrong |
| 13 | NV | `` 0 `` | `` -5 `` | wrong |
| 14 | NV | `` 0 `` | `` -14 `` | wrong |
| 15 | NV | `` 0 `` | `` -11 `` | wrong |
| 16 | NV | `` 0 `` | `` -40 `` | wrong |

Other 6 blanks correct.

## B

### Calculus_-_multivariable_0220 (B, crashed, 0/4 blanks ok)

Differentiation of multivariable functions. Notebook: `B/Calculus_-_multivariable_0220_v1/notebook.ipynb`

> Find the equation of the plane through the point $(3,5,0)$ that is tangent to the surface xy^2+3ye^z=z+90 at $(3,5,0)$. Write it in the form indicated below.
> Equation: $25(x-3)+$ [ANS] $(y-$ [ANS]) $+$ [ANS] $(z-$ [ANS]) $=0$

**Error:** `NameError: name 't' is not defined`

```python
     52 ))
     53 
     54 # In the slice z = 0, the surface becomes xy^2 + 3y = 90.
     55 surface_slice = parametric_plot(
---> 56     ((Integer(90) - Integer(3)*t)/t**Integer(2), t), (t, Integer(3), Integer(7)),
     57     color="blue", legend_label=r"$xy^2+3y=90$"
     58 )
     59
```

Expected: `` 33 ``, `` 5 ``, `` 14 ``, `` 0 ``

### Calculus_-_multivariable_0561 (B, crashed, 0/1 blanks ok)

Vector calculus. Notebook: `B/Calculus_-_multivariable_0561_v1/notebook.ipynb`

> Three small squares, $S_1, S_2,$ and $S_3$, each with side 0.1 and centered at the point $(5, 5, 6)$, lie parallel to the $xy$-, $yz$-and $xz$-planes, respectively. The squares are oriented counterclockwise when viewed from the positive $z$-, $x$-, and $y$-axes, respectively. A vector field $\vec G$ has circulation around $S_1$ of $-2$, around $S_2$ of $-2$, and around $S_3$ of $0.01$. Estimate curl $\vec G$ at the point $(5, 5, 6)$ $\mbox{curl}\vec G \approx$ [ANS]

**Error:** `ValueError: 
S_1,\ +\hat{\mathbf z}
            ^
ParseSyntaxException: Unknown symbol: \mathbf, found '\'  (at char 12), (line:1, col:13)`

```python
     46 panel2 = square_panel(r"$S_2,\ +\hat{\mathbf x}$", r"$y$", r"$z$")
     47 # For the positive y-normal, use z horizontally and x vertically.
     48 panel3 = square_panel(r"$S_3,\ +\hat{\mathbf y}$", r"$z$", r"$x$")
     49 
---> 50 graphics_array([panel1, panel2, panel3]).show(
     51     aspect_ratio=Integer(1), axes=False, figsize=Integer(10)
     52 )
     53 print("__SAGECELL_SEP_6c675f240954__")
```

Expected: `` -200i+j-200k ``

### Calculus_-_single_variable_0098 (B, crashed, 0/33 blanks ok)

Differentiation. Notebook: `B/Calculus_-_single_variable_0098_v1/notebook.ipynb`

> For f(x)=$4x^{2}+5x+5$ fill in the following table at x=3:
> $\begin{array}{ccccc}\hline x & f(x) & \Delta x=x-3 & \Delta f=f(x)-f(3) & \frac{\Delta f}{\Delta x} \\ \hline 2.9 & [ANS] & [ANS] & [ANS] & [ANS] \\ \hline 2.99 & [ANS] & [ANS] & [ANS] & [ANS] \\ \hline 2.999 & [ANS] & [ANS] & [ANS] & [ANS] \\ \hline 2.9999 & [ANS] & [ANS] & [ANS] & [ANS] \\ \hline 3.0001 & [ANS] & [ANS] & [ANS] & [ANS] \\ \hline 3.001 & [ANS] & [ANS] & [ANS] & [ANS] \\ \hline 3.01 & [ANS] & [ANS] & [ANS] & [ANS] \\ \hline 3.1 & [ANS] & [ANS] & [ANS] & [ANS] \\ \hline \end{array}$
> Use the table to estimate $f^\prime(3)$=[ANS]

**Error:** `TypeError: unable to convert '2.9' to a rational`

```python
     31 
     32 f3 = f.subs(x=Integer(3))
     33 display(Math(r"\text{Function value at the target: }\quad f(3)=" + latex(f3)))
     34 print("__SAGECELL_SEP_747942ae740f__")
---> 35 xs = [QQ(s) for s in ['2.9', '2.99', '2.999', '2.9999',
     36                        '3.0001', '3.001', '3.01', '3.1']]
     37 
     38 rows = []
```

Expected: `` 53.14 ``, `` -0.1 ``, `` -2.86 ``, `` 28.6 ``, `` 55.7104 ``, `` -0.01 ``, `` -0.2896 ``, `` 28.96 ``, `` 55.971 ``, `` -0.001 ``, `` -0.028996 ``, `` 28.996 ``, `` 55.9971 ``, `` -0.0001 ``, `` -0.00289996 ``, `` 28.9996 ``, `` 56.0029 ``, `` 0.0001 ``, `` 0.00290004 ``, `` 29.0004 ``, `` 56.029 ``, `` 0.001 ``, `` 0.029004 ``, `` 29.004 ``, `` 56.2904 ``, `` 0.01 ``, `` 0.2904 ``, `` 29.04 ``, `` 58.94 ``, `` 0.1 ``, `` 2.94 ``, `` 29.4 ``, `` 29 ``

### Calculus_-_single_variable_0468 (B, crashed, 0/1 blanks ok)

Applications of differentiation. Notebook: `B/Calculus_-_single_variable_0468_v1/notebook.ipynb`

> Use differentials (or equivalently, a linear approximation) to approximate $\sin(57^{\circ})$ as follows: Let $f(x)=\sin(x)$ and find the equation of the tangent line to $f(x)$ at a "nice" point near $57^{\circ}$. Then use this to approximate $\sin(57^{\circ})$. Approximation=[ANS]

**Error:** `TypeError: Substitution using function-call syntax and unnamed arguments has been removed. You can use named arguments instead, like EXPR(x=..., y=...)`

```python
     36 print("__SAGECELL_SEP_c42e35c56f8f__")
     37 var('x')
     38 f = sin(x)
     39 slope = diff(f, x).subs(x=a)
---> 40 tangent = f(a) + slope*(x - a)
     41 
     42 display(Math(
     43     r"\text{Slope at }x=\frac{\pi}{3}: "
```

Expected: `` 0.83984546500456 ``

### Calculus_-_single_variable_0734 (B, crashed, 0/2 blanks ok)

Applications of integration. Notebook: `B/Calculus_-_single_variable_0734_v1/notebook.ipynb`

> Suppose that an accelerating car goes from 0 mph to 65.5 mph in five seconds. Its velocity is given in the following table, converted from miles per hour to feet per second, so that all time measurements are in seconds. (Note: 1 mph is 22/15 feet per sec=22/15 ft/s.) Find the average acceleration of the car over each of the first two seconds.
> $\begin{array}{ccccccc}\hline t & 0 & 1 & 2 & 3 & 4 & 5 \\ \hline v(t) & 0.00 & 32.73 & 56.73 & 74.18 & 87.27 & 96.00 \\ \hline \end{array}$
> average acceleration over the first second=[ANS] ft/s^2 average aceleration over the second=[ANS] ft/s^2

**Error:** `TypeError: unable to convert '0.00' to a rational`

```python
     26     collected = rel.operator()(a*x, -d.subs({x: Integer(0)}))
     27     return [rel, collected, scale(collected, Integer(1)/a)]
     28 print("__SAGECELL_SEP_1a56e47b974f__")
     29 times = [Integer(0), Integer(1), Integer(2), Integer(3), Integer(4), Integer(5)]
---> 30 velocities = [QQ("0.00"), QQ("32.73"), QQ("56.73"),
     31               QQ("74.18"), QQ("87.27"), QQ("96.00")]
     32 
     33 display(Math(
```

Expected: `` 32.73 ``, `` 24 ``

### Calculus_-_single_variable_0841 (B, crashed, 0/2 blanks ok)

Infinite sequences and series. Notebook: `B/Calculus_-_single_variable_0841_v1/notebook.ipynb`

> Compute $T_2(x)$ at $x=0.8$ for $y=e^{x}$ and use a calculator to compute the error $|e^{x}-T_2(x)|$ at $x=0.3$. $T_2(x)=$ [ANS]
> $|e^{x}-T_2(x)|$=[ANS]

**Error:** `ValueError: 
\lvert e^{0.3}-T_2(0.3)\rvert
^
ParseFatalException: Unknown symbol: \lvert, found '\'  (at char 0), (line:1, col:1)`

```python
     64     + text(r"$\lvert e^{0.3}-T_2(0.3)\rvert$", (RealNumber('0.34'), RealNumber('1.40')), color="purple")
     65 )
     66 
     67 figure = curve_true + curve_approx + answer_point + error_gap + error_endpoints + labels
---> 68 figure.show(figsize=Integer(7), axes_labels=[r"$x$", r"$y$"])
     69 print("__SAGECELL_SEP_43096b1d2f02__")
     70 ANSWERS = [T2, error_at_03]
     71 FINAL_ANSWER = (T2, error_at_03)
```

Expected: `` e^0.8+e^0.8*(x-0.8)+e^0.8/2*(x-0.8)^2 ``, `` 0.0411043 ``

### Calculus_-_single_variable_0948 (B, wrong, 4/8 blanks ok)

Infinite sequences and series. Notebook: `B/Calculus_-_single_variable_0948_v1/notebook.ipynb`

> If $f$ is the Fourier series of $g(x)=5x+7$ for $-8 < x < 8$, then $f(x)=$ [ANS] $+\sum_{n=1}^{\infty} \Bigg[\Big($ [ANS] $\Big)\cos\Big(\frac{n \pi}{8}x\Big)+\Big($ [ANS] $\Big)\sin\Big(\frac{n \pi}{8}x\Big) \Bigg]$ What does $f(-8)$ equal? $\ \ \ \ f(-8)=$ [ANS]
> What does $f(-4)$ equal? $\ \ \ \ f(-4)=$ [ANS]
> What does $f(0)$ equal? $\ \ \ \ f(0)=$ [ANS]
> What does $f(6)$ equal? $\ \ \ \ f(6)=$ [ANS]
> What does $f(8)$ equal? $\ \ \ \ f(8)=$ [ANS]

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 4 | NV | `` 7 `` | `` -13 `` | wrong |
| 5 | NV | `` -13 `` | `` 7 `` | wrong |
| 6 | NV | `` 7 `` | `` 37 `` | wrong |
| 7 | NV | `` 37 `` | `` 7 `` | wrong |

Other 4 blanks correct.

### Differential_equations_0213 (B, crashed, 0/1 blanks ok)

Higher order differential equations. Notebook: `B/Differential_equations_0213_v1/notebook.ipynb`

> Find a particular solution to $ y''+8 y'+16 y= \frac{e^{-4x}}{x^5} $
> $y_{\text p}=$ [ANS]

**Error:** `ValueError: 
y_{\mathrm p}(x)=\frac{e^{-4x}}{12x^3}
   ^
ParseSyntaxException: Unknown symbol: \mathrm, found '\'  (at char 3), (line:1, col:4)`

```python
     65     fontsize=Integer(12)
     66 )
     67 
     68 figure = left_curve + right_curve + marked_point + point_label + solution_label
---> 69 figure.show(figsize=Integer(8))
     70 print("__SAGECELL_SEP_fa7771dd19b4__")
     71 FINAL_ANSWER = y_part
     72 ANSWERS = [y_part]
```

Expected: `` e^(-4 x)/(12 x^3) + a*e^(-4 x) + b*x*e^(-4 x) ``

### Differential_equations_0233 (B, blank, 1/2 blanks ok)

Laplace transforms. Notebook: `B/Differential_equations_0233_v1/notebook.ipynb`

> Take the Laplace transform of the following initial value problem and solve for $Y(s)=\mathcal{L}\lbrace y(t) \rbrace$: y''+{10} y'+{41} y=\begin{cases} t, & 0 \leq t < 1 \cr 0, & 1 \leq t \end{cases} \hspace{0.5in} y(0)=0, \; y'(0)=0 $Y(s)=$ [ANS]. Now find the inverse transform to find $y(t)=$ [ANS]
> $-u_1(t)$ times a similar function to the above and another one given by the second equation below. It's too long to enter in to a blank space. Note: \frac{1}{s^2(s^2+{10} s+41)}= \frac{-\frac{10}{1681} }{s}+ \frac{\frac{1}{41} }{s^2}+ \frac{\frac{10}{1681} (s+5)+ \frac{9}{1681} }{(s+5)^2+4^2} and \frac{s}{s^2(s^2+{10} s+41)}= \frac{\frac{1}{41} }{s}+ \frac{-\frac{1}{41} (s+5)- \frac{5}{41} }{(s+5)^2+4^2}

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 2 | EX | `` -0.00594883997620464+0.024390243902439*t+0.00594883997620464*exp(-5*t)*cos(4*t)+0.00133848899464604*exp(-5*t)*sin(4*t) `` | `` \frac{t}{41}-\frac{10}{1681}+e^{-5t}\left(\frac{10}{1681}\cos(4t)+\frac{9}{6724}\sin(4t)\right)-u(t-1)\left[\frac{t-1}{41}+\frac{31}{1681}-e^{-5(t-1)}\left(\frac{31}{1681}\cos(4(t-1))+\frac{49}{1681}\sin(4(t-1))\right)\right] `` | unparsed (TypeError: Malformed expression: \ !!! frac(t)(41)-\frac(10)(1681)+e^(-5t)\left(\frac(10)(1681)\cos(4t)+\frac(9)(6724)\sin(4t)\righ) |

Other 1 blanks correct.

### Linear_algebra_0244 (B, wrong, 6/16 blanks ok)

Matrix factorizations. Notebook: `B/Linear_algebra_0244_v1/notebook.ipynb`

> Consider the multiplication operator $L_A:\mathbb{R}^4\to\mathbb{R}^4$ where A=\left[\begin{array}{cccc}-1 &-1 &1 &-5\cr-1 &0 &-1 &4\cr 0 &0 &-1 &0\cr 1 &1 &1 &2 \end{array}\right]. Find a matrix $B$ whose row space is smallest $L_A$-invariant subspace that contains the vector $\left(1,-1,0,0\right)$. $B=$ \begin {array}{cccc} [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \end{array}

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 7 | NV | `` 0 `` | `` 2 `` | wrong |
| 8 | NV | `` 0 `` | `` -9 `` | wrong |
| 9 | NV | `` 1 `` | `` -8 `` | wrong |
| 10 | NV | `` 0 `` | `` -9 `` | wrong |
| 11 | NV | `` 0 `` | `` -10 `` | wrong |
| 12 | NV | `` -1 `` | `` -22 `` | wrong |
| 13 | NV | `` 0 `` | `` -5 `` | wrong |
| 14 | NV | `` 0 `` | `` -14 `` | wrong |
| 15 | NV | `` 0 `` | `` -11 `` | wrong |
| 16 | NV | `` 0 `` | `` -40 `` | wrong |

Other 6 blanks correct.

### Linear_algebra_0531 (B, crashed, 0/3 blanks ok)

Determinants. Notebook: `B/Linear_algebra_0531_v1/notebook.ipynb`

> Use Cramer's rule to solve the system \begin{array}{l} 2x_1+3x_2-5x_3=-3 \\ x_1+x_2-x_3=0 \\ 2x_2+x_3=1 \\ \end{array} $x_1=$ [ANS], $x_2=$ [ANS], and $x_3=$ [ANS]

**Error:** `AttributeError: 'sage.matrix.matrix_rational_dense.Matrix_rational_dense' object has no attribute 'with_column'`

```python
     37 print("__SAGECELL_SEP_c1682716878c__")
     38 det_A = A.det()
     39 display(Math(r"\det(A)=" + latex(det_A) + r"\ne 0"))
     40 print("__SAGECELL_SEP_c1682716878c__")
---> 41 A1 = A.with_column(Integer(0), b)
     42 A2 = A.with_column(Integer(1), b)
     43 A3 = A.with_column(Integer(2), b)
     44
```

Expected: `` 1 ``, `` 0 ``, `` 1 ``

## A

### Calculus_-_multivariable_0155 (A, crashed, 0/2 blanks ok)

Concepts for multivariable functions. Notebook: `A/Calculus_-_multivariable_0155_v1/notebook.ipynb`

> Let $f: \mathbb{R} \to \mathbb{R}$ be defined by $f(x)=4x^{2}+5$ and set $y=f(x)$.
> (a) The level sets of $f$ are subsets of $\mathbb{R}^k$ for $k=$ [ANS]
> (b) Find the level set of $f$ at level $y=8$. If there is more than one answer, enter your answers as a comma separated list. [ANS]

**Error:** `SyntaxError: invalid syntax (1505508069.py, line 30)`

```python
     22      d = (rel.lhs() - rel.rhs()).expand()
     23      if d.degree(x) != 1:
     24          raise ValueError("isolate needs a relation linear in x")
     25      a = d.coefficient(x)
     26      collected = rel.operator()(a*x, -d.subs({x: 0}))
     27      return [rel, collected, scale(collected, 1/a)]
     28  
     29  var('x')
---> 30  domain_space = R.<x>
     31  k = domain_space.ngens()
     32  show_step(r"Domain and ambient dimension", domain_space, k)
     33  
```

Expected: `` 1 ``, `` (0.866025, -0.866025) ``

### Calculus_-_multivariable_0303 (A, crashed, 0/1 blanks ok)

Differentiation of multivariable functions. Notebook: `A/Calculus_-_multivariable_0303_v1/notebook.ipynb`

> At a certain point on a heated metal plate, the greatest rate of temperature increase, 5 degrees Celsius per meter, is toward the northeast. If an object at this point moves directly north, at what rate is the temperature increasing? [ANS] degrees Celsius per meter

**Error:** `AttributeError: 'FreeModule_ambient_field_with_category.element_class' object has no attribute 'dot'`

```python
     33 print("__SAGECELL_SEP_c39f28c60697__")
     34 u_N = vector(SR, [Integer(0), Integer(1)])
     35 show_step(r"Represent the northward unit direction", u_N)
     36 print("__SAGECELL_SEP_c39f28c60697__")
---> 37 rate_dot = gradient.dot(u_N)
     38 rate_exact = rate_dot.simplify_full()
     39 rate_decimal = rate_exact.n(digits=Integer(6))
     40 show_step(r"Take $\nabla T(P)\cdot\mathbf u_N$", rate_dot, rate_exact, rate_decimal)
```

Expected: `` 5/[sqrt(2)] ``

### Calculus_-_multivariable_0318 (A, wrong, 0/2 blanks ok)

Differentiation of multivariable functions. Notebook: `A/Calculus_-_multivariable_0318_v1/notebook.ipynb`

> A company operates two plants which manufacture the same item and whose total cost functions are C_1=9+0.03 q_1^2 \quad\mbox{and}\quad C_2=4.4+0.05 q_2^2, where $q_1$ and $q_2$ are the quantities produced by each plant. The total quantity demanded, $q=q_1+q_2$, is related to the price, $p$, by p=40-0.05 q. How much should each plant produce in order to maximize the company's profit? $q_1=$ [ANS]
> $q_2=$ [ANS]
> Adapted from M. Rosser, Basic Mathematics for Economists, p. 318 (New York: Routledge, 1993). Adapted from M. Rosser, Basic Mathematics for Economists, p. 318 (New York: Routledge, 1993).

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 1 | NV | `` 40/[2*(2*0.03+0.05)] `` | `` 0 `` | wrong |
| 2 | NV | `` 40*0.03/[2*(2*0.03+0.05)*0.05] `` | `` 0 `` | wrong |

### Calculus_-_multivariable_0325 (A, wrong, 4/5 blanks ok)

Differentiation of multivariable functions. Notebook: `A/Calculus_-_multivariable_0325_v1/notebook.ipynb`

> (a) Find the critical point of $f(x,y)=\left(4x^{2}-y\right)\!\left(x^{2}+3y\right)$. $(x,y)=$ [ANS]
> (b) Find the discriminant, $D(x,y)$ for the function. $D(x,y)=$ [ANS]
> what is the value of the discriminant at the critical point? $D=$ [ANS]
> What does this tell us about the critical point? [ANS] (c) Sketch contours near the critical point to determine, or confirm, whether it is a local maximum, a local minimum, a saddle point, or none of these. [ANS]

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 4 | MCS | `` The discriminant doesn `` | `` NONE `` | wrong |

Other 4 blanks correct.

### Calculus_-_multivariable_0374 (A, crashed, 0/1 blanks ok)

Integration of multivariable functions. Notebook: `A/Calculus_-_multivariable_0374_v1/notebook.ipynb`

> Evaluate the integral $\int_R 6xy\,dA$, where $R$ is the triangle $7x+y \le 7,\ x \ge 0,\ y \ge 0$. $\int_R 6xy\,dA=$ [ANS]

**Error:** `TypeError: unsupported operand type(s) for &: 'sage.symbolic.expression.Expression' and 'sage.symbolic.expression.Expression'`

```python
     30 fence = Integer(7)*x + y == Integer(7)
     31 x_intercept = Integer(7)/Integer(7)
     32 y_intercept = Integer(7)
     33 fence_y = Integer(7) - Integer(7)*x
---> 34 show_step(r"Find the intercepts and vertical-slice bounds", (Integer(0), y_intercept), (x_intercept, Integer(0)), (Integer(0) <= x) & (x <= x_intercept), (Integer(0) <= y) & (y <= fence_y))
     35 print("__SAGECELL_SEP_e4b4ba6553b9__")
     36 integrand = Integer(6)*x*y
     37 inner = integral(integrand, y, Integer(0), fence_y)
```

Expected: `` 49*6/24 ``

### Calculus_-_multivariable_0408 (A, crashed, 0/1 blanks ok)

Integration of multivariable functions. Notebook: `A/Calculus_-_multivariable_0408_v1/notebook.ipynb`

> Use a triple integral to find the volume of the solid bounded by the parabolic cylinder $y=8x^2$ and the planes $z=0, z=6$ and $y=6$. [ANS]

**Error:** `TypeError: integrate() got multiple values for argument 'hold'`

```python
     33 z_limits = (Integer(0), Integer(6))
     34 show_step(r"Footprint and height bounds", x_limits, y_limits, z_limits)
     35 print("__SAGECELL_SEP_7753173484dc__")
     36 from sage.symbolic.integration.integral import integrate
---> 37 V_setup = integral(Integer(1), z, Integer(0), Integer(6), y, Integer(8)*x**Integer(2), Integer(6), x, -a, a, hold=True)
     38 show_step(r"Integral in the order $dz\,dy\,dx$", V_setup)
     39 print("__SAGECELL_SEP_7753173484dc__")
     40 inner_z = integral(Integer(1), z, Integer(0), Integer(6))
```

Expected: `` 41.569219381653 ``

### Calculus_-_multivariable_0513 (A, crashed, 0/1 blanks ok)

Vector calculus. Notebook: `A/Calculus_-_multivariable_0513_v1/notebook.ipynb`

> If $\int_C \vec F \cdot d\vec r=\int_C (3x+y^{3})\,dx+(x^{2} y)\,dy$, what is $\vec F$? $\vec F=$ [ANS]

**Error:** `TypeError: can only concatenate tuple (not "FreeModule_ambient_field_with_category.element_class") to tuple`

```python
     40 difference = (reconstructed - given).simplify_full()
     41 show_step(r"Assemble $\vec F=(P,Q)$ and check the integrand", F, reconstructed, difference)
     42 print("__SAGECELL_SEP_4947063dc5a7__")
     43 sample = vector([P.subs({x: Integer(1), y: Integer(1)}), Q.subs({x: Integer(1), y: Integer(1)})])
---> 44 g = point((Integer(1), Integer(1)), color='red', size=Integer(35), legend_label='Maya at (1,1)') + arrow((Integer(1), Integer(1)), (Integer(1), Integer(1)) + sample, color='blue', legend_label='Field vector (4,1)')
     45 g.axes_labels(['$x$', '$y$'])
     46 g.set_axes_range(-RealNumber('0.5'), Integer(6), -RealNumber('0.5'), Integer(3))
     47 g.show()
```

Expected: `` (3*x+y^3)i+x^2*yj ``

### Calculus_-_multivariable_0561 (A, crashed, 0/1 blanks ok)

Vector calculus. Notebook: `A/Calculus_-_multivariable_0561_v1/notebook.ipynb`

> Three small squares, $S_1, S_2,$ and $S_3$, each with side 0.1 and centered at the point $(5, 5, 6)$, lie parallel to the $xy$-, $yz$-and $xz$-planes, respectively. The squares are oriented counterclockwise when viewed from the positive $z$-, $x$-, and $y$-axes, respectively. A vector field $\vec G$ has circulation around $S_1$ of $-2$, around $S_2$ of $-2$, and around $S_3$ of $0.01$. Estimate curl $\vec G$ at the point $(5, 5, 6)$ $\mbox{curl}\vec G \approx$ [ANS]

**Error:** `SyntaxError: closing parenthesis ')' does not match opening parenthesis '[' (1583446625.py, line 53)`

```python
     45  given = [circulation['S1'], circulation['S2'], circulation['S3']]
     46  show_step(r"Recovered circulations for $S_1,S_2,S_3$, followed by measurements", recovered, given)
     47  
     48  from sage.plot.arrow import arrow
     49  
     50  xy = polygon([(-0.45,-0.45),(0.45,-0.45),(0.45,0.45),(-0.45,0.45)], color='steelblue', fill=True, alpha=0.35) + arrow((0,0),(0,0.32), color='navy') + text('$S_1$: $xy$, $+z$; $\Gamma_1=-2$', (0,-0.68), color='navy')
     51  yz = polygon([(-0.45,-0.45),(0.45,-0.45),(0.45,0.45),(-0.45,0.45)], color='seagreen', fill=True, alpha=0.35) + arrow((0,0),(0,0.32), color='darkgreen') + text('$S_2$: $yz$, $+x$; $\Gamma_2=-2$', (0,-0.68), color='darkgreen')
     52  xz = polygon([(-0.45,-0.45),(0.45,-0.45),(0.45,0.45),(-0.45,0.45)], color='darkorange', fill=True, alpha=0.35) + arrow((0,0),(0,0.32), color='saddlebrown') + text('$S_3$: $xz$, $+y$; $\Gamma_3=0.01$', (0,-0.68), color='saddlebrown')
---> 53  g = graphics_array([[xy, yz, xz])
     54  g.show()
     55  
     56  FINAL_ANSWER = curl_estimate
```

Expected: `` -200i+j-200k ``

### Calculus_-_multivariable_0611 (A, crashed, 0/1 blanks ok)

Vector calculus. Notebook: `A/Calculus_-_multivariable_0611_v1/notebook.ipynb`

> Calculate the flux of the vector field $\vec{F}(x,y,z)=\cos(x^2+y^2) \vec{k}$ through the disk $x^2+y^2 \leq 36$ oriented upward in the plane $z=3$.
> Flux=[ANS]

**Error:** `TypeError: disk() missing 1 required positional argument: 'angle'`

```python
     50 flux_approx = numerical_approx(flux)
     51 show_step(r"Radial antiderivative, derivative check, and numerical flux", radial_antiderivative, radial_check, flux_approx)
     52 print("__SAGECELL_SEP_d613d87d9e69__")
     53 var('t')
---> 54 disk_fill = disk((Integer(0), Integer(0)), Integer(6), color='lightblue', alpha=RealNumber('0.35'), legend_label='disk: r <= 6')
     55 disk_edge = parametric_plot((Integer(6)*cos(theta), Integer(6)*sin(theta)), (theta, Integer(0), Integer(2)*pi), color='navy', legend_label='boundary r = 6')
     56 ring = parametric_plot((Integer(3)*cos(theta), Integer(3)*sin(theta)), (theta, Integer(0), Integer(2)*pi), color='green', linestyle='--', legend_label='sample ring r = 3')
     57 radius_seg = parametric_plot((t*cos(pi/Integer(4)), t*sin(pi/Integer(4))), (t, Integer(0), Integer(6)), color='darkorange', legend_label='radial direction')
```

Expected: `` -3.11577 ``

### Calculus_-_multivariable_0660 (A, wrong, 25/45 blanks ok)

Fundamental theorems. Notebook: `A/Calculus_-_multivariable_0660_v1/notebook.ipynb`

> Compute the flux integral $\int_S\vec F\cdot d\vec A$ in two ways, directly and using the Divergence Theorem. $S$ is the surface of the box with faces $x=3,x=5,y=0,y=2,z=0,z=3$, closed and oriented outward, and $\vec{F}=2x^{2}\vec i+2y^{2}\vec j+3z^{2}\vec k$. Using the Divergence Theorem, $\int_S\vec F\cdot d\vec A=\int_a^b\int_c^d\int_p^q\,$ [ANS] $\,dz\,dy\,dx=$ [ANS], where $a=$ [ANS], $b=$ [ANS], $c=$ [ANS], $d=$ [ANS], $p=$ [ANS] and $q=$ [ANS]. Next, calculating directly, we have $\int_S\vec F\cdot d\vec A=$ (the sum of the flux through each of the six faces of the box). Calculating the flux through each face separately, we have: On $x=5$, $\int_S\vec F\cdot d\vec A=\int_a^b\int_c^d$ [ANS] $dz\,dy$=[ANS]
> where $a=$ [ANS], $b=$ [ANS], $c=$ [ANS] and $d=$ [ANS]. On $x=3$, $\int_S\vec F\cdot d\vec A=\int_a^b\int_c^d$ [ANS] $dz\,dy$=[ANS]
> where $a=$ [ANS], $b=$ [ANS], $c=$ [ANS] and $d=$ [ANS]. On $y=2$, $\int_S\vec F\cdot d\vec A=\int_a^b\int_c^d$ [ANS] $dz\,dx$=[ANS]
> where $a=$ [ANS], $b=$ [ANS], $c=$ [ANS] and $d=$ [ANS]. On $y=0$, $\int_S\vec F\cdot d\vec A=\int_a^b\int_c^d$ [ANS] $dz\,dx$=[ANS]
> where $a=$ [ANS], $b=$ [ANS], $c=$ [ANS] and $d=$ [ANS]. On $z=3$, $\int_S\vec F\cdot d\vec A=\int_a^b\int_c^d$ [ANS] $dy\,dx$=[ANS]
> where $a=$ [ANS], $b=$ [ANS], $c=$ [ANS] and $d=$ [ANS]. And on $z=0$, $\int_S\vec F\cdot d\vec A=\int_a^b\int_c^d$ [ANS] $dy\,dx$=[ANS]
> where $a=$ [ANS], $b=$ [ANS], $c=$ [ANS] and $d=$ [ANS]. Thus, summing these, we have $\int_S\vec F\cdot d\vec A=$ [ANS]

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 12 | NV | `` 2 `` | `` 3 `` | wrong |
| 14 | NV | `` 3 `` | `` 2 `` | wrong |
| 18 | NV | `` 2 `` | `` 3 `` | wrong |
| 20 | NV | `` 3 `` | `` 2 `` | wrong |
| 23 | NV | `` 3 `` | `` 0 `` | wrong |
| 24 | NV | `` 5 `` | `` 3 `` | wrong |
| 25 | NV | `` 0 `` | `` 3 `` | wrong |
| 26 | NV | `` 3 `` | `` 5 `` | wrong |
| 29 | NV | `` 3 `` | `` 0 `` | wrong |
| 30 | NV | `` 5 `` | `` 3 `` | wrong |
| 31 | NV | `` 0 `` | `` 3 `` | wrong |
| 32 | NV | `` 3 `` | `` 5 `` | wrong |
| 35 | NV | `` 3 `` | `` 0 `` | wrong |
| 36 | NV | `` 5 `` | `` 2 `` | wrong |
| 37 | NV | `` 0 `` | `` 3 `` | wrong |
| 38 | NV | `` 2 `` | `` 5 `` | wrong |
| 41 | NV | `` 3 `` | `` 0 `` | wrong |
| 42 | NV | `` 5 `` | `` 2 `` | wrong |
| 43 | NV | `` 0 `` | `` 3 `` | wrong |
| 44 | NV | `` 2 `` | `` 5 `` | wrong |

Other 25 blanks correct.

### Calculus_-_single_variable_0242 (A, crashed, 0/2 blanks ok)

Differentiation. Notebook: `A/Calculus_-_single_variable_0242_v1/notebook.ipynb`

> Find equations for two lines through the origin that are tangent to the ellipse 5x^{2}-160x+y^{2}+79=0 Enter the equation of the line with the smaller slope first. $y=$ [ANS]
> $y=$ [ANS]

**Error:** `AttributeError: 'sage.rings.rational.Rational' object has no attribute 'simplify_full'`

```python
     47 line_equations = [y == slope*x for slope in slopes]
     48 show_step(r"Take both square roots and order the line equations", m**Integer(2) == m_squared, slopes, line_equations)
     49 print("__SAGECELL_SEP_20a7b4288ee4__")
     50 A_tangent = Integer(5) + m_squared
---> 51 contact_x = (QQ(Integer(160))/(Integer(2)*A_tangent)).simplify_full()
     52 contact_y_values = [slope*contact_x for slope in slopes]
     53 check_discriminant = (disc.subs(m**Integer(2) == m_squared)).simplify_full()
     54 show_step(r"Check the repeated root and contact points", A_tangent, contact_x, contact_y_values, check_discriminant)
```

Expected: `` -[sqrt(6005)*x]/[1*sqrt(79)] ``, `` sqrt(6005)*x/[1*sqrt(79)] ``

### Calculus_-_single_variable_0604 (A, crashed, 0/1 blanks ok)

Techniques of integration. Notebook: `A/Calculus_-_single_variable_0604_v1/notebook.ipynb`

> Evaluate the indefinite integral. $\int \tan^{3}\!\left(x\right)\sec^{9}\!\left(x\right) \, dx$=[ANS] $+C$.

**Error:** `SyntaxError: expression cannot contain assignment, perhaps you meant "=="? (1884328108.py, line 33)`

```python
     25      a = d.coefficient(x)
     26      collected = rel.operator()(a*x, -d.subs({x: 0}))
     27      return [rel, collected, scale(collected, 1/a)]
     28  
     29  var('x u')
     30  integrand = tan(x)^3 * sec(x)^9
     31  factored = tan(x)^2 * sec(x)^8 * (sec(x) * tan(x))
     32  remainder = (sec(x)^2 - 1) * sec(x)^8
---> 33  polynomial_factor = remainder.subs(sec(x)=u)
     34  show_step(r"Factor out $du$ and rewrite the remainder", integrand, factored, polynomial_factor)
     35  
     36  polynomial = expand((u^2 - 1) * u^8)
```

Expected: `` 1/11*[sec(x)]^11-1/9*[sec(x)]^9 ``

### Calculus_-_single_variable_0733 (A, crashed, 0/2 blanks ok)

Applications of integration. Notebook: `A/Calculus_-_single_variable_0733_v1/notebook.ipynb`

> A student is speeding down Route 11 in his fancy red Porsche when his radar system warns him of an obstacle 400 feet ahead. He immediately applies the brakes, starts to slow down, and spots a skunk in the road directly ahead of him. The "black box" in the Porsche records the car's speed every two seconds, producing the following table. The speed decreases throughout the 10 seconds it takes to stop, although not necessarily at a uniform rate.
> $\begin{array}{ccccccc}\hline Time since brakes applied (sec) & 0 & 2 & 4 & 6 & 8 & 10 \\ \hline Speed (ft/sec) & 115 & 80 & 55 & 30 & 5 & 0 \\ \hline \end{array}$
> A. What is your best estimate of the total distance the student's car traveled before coming to rest (note that the best estimate is probably not the over or under estimate that you can most easily find)? distance=[ANS] ft B. Which one of the following statements can you justify from the information given? [ANS] A. The car stopped before getting to the skunk. B. The "black box" data is inconclusive. The skunk may or may not have been hit. C. The skunk was hit by the car.

**Error:** `TypeError: unable to convert (0, 115) to a symbolic expression`

```python
     44 skunk_between_bounds = right_bound < d_skunk and d_skunk < left_bound
     45 show_step(r"Is the skunk distance between the lower and upper bounds?", skunk_between_bounds)
     46 print("__SAGECELL_SEP_3b128b474c1c__")
     47 pts = list(zip(times, speeds))
---> 48 g = plot(pts, color='black', linestyle='--', legend_label='Joined readings', xmin=Integer(0), xmax=Integer(10), ymin=Integer(0), ymax=Integer(125))
     49 left_rectangles = sum([polygon([(times[i], Integer(0)), (times[i], speeds[i]), (times[i+Integer(1)], speeds[i]), (times[i+Integer(1)], Integer(0))], color='lightblue', alpha=RealNumber('0.35')) for i in range(interval_count)])
     50 right_rectangles = sum([polygon([(times[i], Integer(0)), (times[i], speeds[i+Integer(1)]), (times[i+Integer(1)], speeds[i+Integer(1)]), (times[i+Integer(1)], Integer(0))], color='lightgreen', alpha=RealNumber('0.35')) for i in range(interval_count)])
     51 trapezoids = sum([polygon([(times[i], Integer(0)), (times[i], speeds[i]), (times[i+Integer(1)], speeds[i+Integer(1)]), (times[i+Integer(1)], Integer(0))], color='orange', alpha=RealNumber('0.35')) for i in range(interval_count)])
```

Expected: `` 455 ``, `` B ``

### Calculus_-_single_variable_0841 (A, wrong, 0/2 blanks ok)

Infinite sequences and series. Notebook: `A/Calculus_-_single_variable_0841_v1/notebook.ipynb`

> Compute $T_2(x)$ at $x=0.8$ for $y=e^{x}$ and use a calculator to compute the error $|e^{x}-T_2(x)|$ at $x=0.3$. $T_2(x)=$ [ANS]
> $|e^{x}-T_2(x)|$=[ANS]

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 1 | EX | `` e^0.8+e^0.8*(x-0.8)+e^0.8/2*(x-0.8)^2 `` | `` 53/25 `` | wrong |
| 2 | NV | `` 0.0411043 `` | `` abs(e^(3/10) - 269/200) `` | wrong |

### Differential_equations_0052 (A, crashed, 0/3 blanks ok)

First order differential equations. Notebook: `A/Differential_equations_0052_v1/notebook.ipynb`

> A. Find $y$ in terms of $x$ if \frac{dy}{dx} =x^{8}y^{-5} and $y(0)=6.$ $y(x)=$ [ANS].
> B. For what $x$-interval is the solution defined? (Your answers should be numbers or plus or minus infinity. For plus infinity enter "PINF"; for minus infinity enter "MINF".) The solution is defined on the interval: [ANS] $< x <$ [ANS].

**Error:** `ValueError: isolate needs a relation linear in x`

```python
     41 var('x')
     42 inside = C1 + Integer(2)/Integer(3)*x**Integer(9)
     43 domain_relation = inside > Integer(0)
     44 endpoint_relation = x**Integer(9) > -Integer(3)*C1/Integer(2)
---> 45 lines = isolate(endpoint_relation, x)
     46 lower_endpoint = lines[-Integer(1)].rhs()
     47 interval_set = RealSet(lines[-Integer(1)])
     48 show_step(r"Require a positive radicand, then solve for $x$", domain_relation, endpoint_relation, *lines, interval_set)
```

Expected: `` (6/9*x^9+6^6)^(1/6) ``, `` -(9/6*6^6)^(1/9) ``, `` PINF ``

### Differential_equations_0144 (A, wrong, 0/2 blanks ok)

First order differential equations. Notebook: `A/Differential_equations_0144_v1/notebook.ipynb`

> A body of mass $5$ kg is projected vertically upward with an initial velocity $77$ meters per second.
> The gravitational constant is $g=9.8 m/s^2$. The air resistance is equal to $k|v|$ where $k$ is a constant.
> Find a formula for the velocity at any time (in terms of $k$): $v(t)=$ [ANS]
> Find the limit of this velocity for a fixed time $t_0$ as the air resistance coefficient $k$ goes to $0$. (Write $t_0$ as t0 in your answer.) $v(t_0)=$ [ANS]
> How does this compare with the solution to the equation for velocity when there is no air resistance?
> This illustrates an important fact, related to the fundamental theorem of ODE and called 'continuous dependence' on parameters and initial conditions. What this means is that, for a fixed time, changing the initial conditions slightly, or changing the parameters slightly, only slightly changes the value at time $t$.
> The fact that the terminal time $t$ under consideration is a fixed, finite number is important. If you consider 'infinite' $t$, or the 'final' result you may get very different answers. Consider for example a solution to $y'=y$, whose initial condition is essentially zero, but which might vary a bit positive or negative. If the initial condition is positive the "final" result is plus infinity, but if the initial condition is negative the final condition is negative infinity.

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 1 | EX | `` -5*9.8/k + (77 + 5*9.8/k)*exp(-k*t/5) `` | `` 7*(35/k + 11)*e^(-1/5*k*t) - 245/k `` | wrong |
| 2 | EX | `` 77 - t0*9.8 `` | `` -49*t0 + 77 `` | wrong |

### Differential_equations_0213 (A, wrong, 0/1 blanks ok)

Higher order differential equations. Notebook: `A/Differential_equations_0213_v1/notebook.ipynb`

> Find a particular solution to $ y''+8 y'+16 y= \frac{e^{-4x}}{x^5} $
> $y_{\text p}=$ [ANS]

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 1 | EX | `` e^(-4 x)/(12 x^3) + a*e^(-4 x) + b*x*e^(-4 x) `` | `` 1/12*e^(-4*x)/x^3 `` | wrong |

### Differential_equations_0233 (A, wrong, 1/2 blanks ok)

Laplace transforms. Notebook: `A/Differential_equations_0233_v1/notebook.ipynb`

> Take the Laplace transform of the following initial value problem and solve for $Y(s)=\mathcal{L}\lbrace y(t) \rbrace$: y''+{10} y'+{41} y=\begin{cases} t, & 0 \leq t < 1 \cr 0, & 1 \leq t \end{cases} \hspace{0.5in} y(0)=0, \; y'(0)=0 $Y(s)=$ [ANS]. Now find the inverse transform to find $y(t)=$ [ANS]
> $-u_1(t)$ times a similar function to the above and another one given by the second equation below. It's too long to enter in to a blank space. Note: \frac{1}{s^2(s^2+{10} s+41)}= \frac{-\frac{10}{1681} }{s}+ \frac{\frac{1}{41} }{s^2}+ \frac{\frac{10}{1681} (s+5)+ \frac{9}{1681} }{(s+5)^2+4^2} and \frac{s}{s^2(s^2+{10} s+41)}= \frac{\frac{1}{41} }{s}+ \frac{-\frac{1}{41} (s+5)- \frac{5}{41} }{(s+5)^2+4^2}

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 2 | EX | `` -0.00594883997620464+0.024390243902439*t+0.00594883997620464*exp(-5*t)*cos(4*t)+0.00133848899464604*exp(-5*t)*sin(4*t) `` | `` (10/1681*cos(4*t)*e^(-5*t) + 9/6724*e^(-5*t)*sin(4*t) + 1/41*t - 10/1681, 10/1681*cos(4*t)*e^(-5*t) + 1/1681*(31*cos(4*t - 4) + 49*sin(4*t - 4))*e^(-5*t + 5) + 9/6724*e^(-5*t)*sin(4*t)) `` | wrong |

Other 1 blanks correct.

### Linear_algebra_0244 (A, wrong, 6/16 blanks ok)

Matrix factorizations. Notebook: `A/Linear_algebra_0244_v1/notebook.ipynb`

> Consider the multiplication operator $L_A:\mathbb{R}^4\to\mathbb{R}^4$ where A=\left[\begin{array}{cccc}-1 &-1 &1 &-5\cr-1 &0 &-1 &4\cr 0 &0 &-1 &0\cr 1 &1 &1 &2 \end{array}\right]. Find a matrix $B$ whose row space is smallest $L_A$-invariant subspace that contains the vector $\left(1,-1,0,0\right)$. $B=$ \begin {array}{cccc} [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \\ [ANS] & [ANS] & [ANS] & [ANS] \end{array}

| # | type | expected | answer | verdict |
|---|---|---|---|---|
| 7 | NV | `` 0 `` | `` 2 `` | wrong |
| 8 | NV | `` 0 `` | `` -9 `` | wrong |
| 9 | NV | `` 1 `` | `` -8 `` | wrong |
| 10 | NV | `` 0 `` | `` -9 `` | wrong |
| 11 | NV | `` 0 `` | `` -10 `` | wrong |
| 12 | NV | `` -1 `` | `` -22 `` | wrong |
| 13 | NV | `` 0 `` | `` -5 `` | wrong |
| 14 | NV | `` 0 `` | `` -14 `` | wrong |
| 15 | NV | `` 0 `` | `` -11 `` | wrong |
| 16 | NV | `` 0 `` | `` -40 `` | wrong |

Other 6 blanks correct.

### Linear_algebra_0266 (A, crashed, 0/1 blanks ok)

Euclidean spaces. Notebook: `A/Linear_algebra_0266_v1/notebook.ipynb`

> Let ${\bf u}_1=\left[{\begin{matrix}4 \cr-2 \cr-3 \cr \end{matrix}}\right]$, and ${\bf u}_2=\left[{\begin{matrix}16 \cr-12 \cr-14 \cr \end{matrix}}\right]$. Select all of the vectors that are not in the span of $\lbrace {\bf u}_1, {\bf u}_2 \rbrace$. [ANS] A\. All vectors in ${\mathbb R}^3$ are in the span. B\. The vector $\left[{\begin{matrix}-3*16 \cr-3*-12 \cr-3*-14+1 \cr \end{matrix}}\right]+6 \left[{\begin{matrix}4 \cr-2 \cr-3 \cr \end{matrix}}\right]\ $ is not in the span. C\. The vector $\left[{\begin{matrix}0 \cr 1 \cr 0 \cr \end{matrix}}\right]$ is not in the span. D\. The vector $6\left[{\begin{matrix}16 \cr-12 \cr-14 \cr \end{matrix}}\right]$ is not in the span. E\. The vector $\left[{\begin{matrix}4 \cr-2 \cr-3 \cr \end{matrix}}\right]$ is not in the span. F\. The vector $\left[{\begin{matrix}-5*4+4 \cr-5*-2 \cr-5*-3 \cr \end{matrix}}\right]$ is not in the span. G\. The vector $\left[{\begin{matrix}16 \cr-12 \cr-14 \cr \end{matrix}}\right]$ is not in the span. H\. The vector $-3 \left[{\begin{matrix}16 \cr-12 \cr-14 \cr \end{matrix}}\right]+6 \left[{\begin{matrix}4 \cr-2 \cr-3 \cr \end{matrix}}\right]\ $ is not in the span. I\. The vector $\left[{\begin{matrix}0 \cr 0 \cr 0 \cr \end{matrix}}\right]$ is not in the span. J\. The vector $\left[{\begin{matrix}1 \cr 0 \cr 0 \cr \end{matrix}}\right]$ is not in the span. K\. We cannot tell which vectors are in the span.

**Error:** `NameError: name 'test' is not defined`

```python
     35 show_step(r"Coordinate equations, cancellation coefficients, and determinant", system, combo, det)
     36 print("__SAGECELL_SEP_afee1a943a20__")
     37 lhs = x-y+Integer(2)*z
     38 condition = (x-y+Integer(2)*z == Integer(0))
---> 39 all_in_span_false = test(vector(QQ, [Integer(1), Integer(0), Integer(0)])) != Integer(0)
     40 show_step(r"The resulting membership condition and a witness against choice A", lhs, condition, all_in_span_false)
     41 print("__SAGECELL_SEP_afee1a943a20__")
     42 def test(v):
```

Expected: `` BCFJ ``
