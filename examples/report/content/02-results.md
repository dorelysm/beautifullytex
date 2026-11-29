# Method and results {#sec:method}

## Pipeline

The pipeline has three stages, summarized in @tbl:stages.

| Stage | Input | Output | Effort |
|:------|:------|:-------|-------:|
| Convert | Markdown, YAML | LaTeX | low |
| Compile | LaTeX | Tagged PDF | medium |
| Check | PDF, logs | Short report | low |

Table: Stages of the build pipeline. {#tbl:stages}

## A figure

@fig:flow shows the idea as a diagram. The alternative text is passed to the PDF so assistive technology can describe it.

![The three build stages: Markdown to LaTeX to PDF](figures/pipeline.png "Flow diagram with three boxes connected by arrows: Markdown, LaTeX and PDF."){#fig:flow width=0.8}

## Equations

Inline math such as $e^{i\pi} + 1 = 0$ sits in the text. A numbered display equation, referenced as @eq:gauss, looks like this:

$$
\int_{-\infty}^{\infty} e^{-x^2}\,dx = \sqrt{\pi}
$$ {#eq:gauss}

## Code {#sec:results}

Fenced code blocks are typeset with a monospace font and a light background:

```python
def fib(n: int) -> int:
    """Return the n-th Fibonacci number."""
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a
```

> [!TIP]
> Use the `check` script after each build. It reports missing alt text, undefined citations and PDF metadata problems in a few lines.

## Conclusion

Plain text in, accessible and attractive PDF out [@knuth1984; @lamport1994]. Change `palette` in `document.yaml` to `ember`, `forest`, `violet` or `mono` and rebuild to restyle the whole document.
