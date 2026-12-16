import json
from copy import deepcopy
from uuid import uuid4


def diagnose(nb, run):
    cells = [(i, c["source"]) for i, c in enumerate(nb["cells"]) if c["cell_type"] == "code"]
    if not cells:
        return {"errors": []}
    marker = f"__MAS_DIAG_{uuid4().hex}__"
    script = f"""
def _mas_diagnose():
    import json
    from sage.repl.preparse import preparse
    errors = []
    for index, source in json.loads({json.dumps(cells)!r}):
        try:
            exec(compile(preparse(source), "cell " + str(index), "exec"), globals())
        except Exception as exc:
            errors.append(dict(cell=index, error=type(exc).__name__ + ": " + str(exc)))
    print("\\n{marker}" + json.dumps(errors))
_mas_diagnose()
"""
    for line in run(script).splitlines():
        if line.startswith(marker):
            return {"errors": json.loads(line[len(marker):])}
    raise RuntimeError("Sage returned no cell diagnostics")


def apply_patches(nb, patches, allowed):
    revised = deepcopy(nb)
    cells = revised["cells"]
    allowed = set(allowed)
    for patch in patches:
        if not isinstance(patch, dict):
            continue
        index, source = patch.get("cell"), patch.get("source")
        if type(index) is not int or index not in allowed or not 0 <= index < len(cells):
            continue
        cell = cells[index]
        if cell["cell_type"] != "code" or cell.get("metadata", {}).get("mas_locked"):
            continue
        if isinstance(source, str) and source.strip() and source != cell["source"]:
            cell.update(source=source, outputs=[], execution_count=None)
    return revised
