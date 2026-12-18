import ast
import re


def schema_prompt(n_blanks: int) -> str:
    return (
        f'Include "blank_schema" in the JSON as a list of exactly {n_blanks} objects in [ANS] order. '
        'Infer only the requested format from the question. Never include solutions. '
        'Each object has "type": "scalar" (numeric), "expression" (may contain variables), '
        '"equation", "interval", "vector" (ordered components), "choice", "multiple_choice" '
        '(select all that apply), or "unordered_list" (any order). '
        'Use expression for symbolic combinations of named vectors, vector for coordinates. '
        'For both choice types include "choices" with all allowed string labels, e.g. ["T","F"]. '
        'Use choice for categorical answers. Use optional "quantity" and "units" strings to identify the target. '
        'For vector and unordered_list include integer "length" only if known. '
        'Use no other fields.'
    )


def validate_schema(schema, n_blanks: int) -> list[str]:
    if not isinstance(schema, list):
        return ["blank_schema must be a list"]
    errors = []
    if len(schema) != n_blanks:
        errors.append(f"blank_schema has {len(schema)} entries, expected {n_blanks}")
    for i, spec in enumerate(schema, 1):
        kind = spec.get("type") if isinstance(spec, dict) else None
        if kind not in ("scalar", "expression", "choice", "multiple_choice", "vector", "unordered_list",
                        "equation", "interval"):
            errors.append(f"Blank {i}: invalid or missing type")
            continue
        fields = {"type", "quantity", "units"}
        for field in ("quantity", "units"):
            if field in spec and not isinstance(spec[field], str):
                errors.append(f"Blank {i}: {field} must be text")
        if kind in ("choice", "multiple_choice"):
            fields.add("choices")
            labels = spec.get("choices")
            if (not isinstance(labels, list) or not labels
                    or not all(isinstance(s, str) and s.strip() for s in labels)
                    or len({s.strip() for s in labels}) != len(labels)):
                errors.append(f"Blank {i}: choices must be a list of distinct nonempty strings")
        if kind in ("vector", "unordered_list"):
            fields.add("length")
            size = spec.get("length")
            if "length" in spec and (type(size) is not int or size < 0):
                errors.append(f"Blank {i}: length must be a nonnegative integer")
        if spec.keys() - fields:
            errors.append(f"Blank {i}: unexpected fields for {kind}")
    return errors


_FUNCTIONS = set("sqrt abs exp log ln sin cos tan arcsin arccos arctan sinh cosh tanh floor ceil".split())


def _expression(node, symbolic=True):
    if isinstance(node, ast.Constant):
        return type(node.value) in (int, float, complex)
    if isinstance(node, ast.Name):
        return symbolic or node.id in ("pi", "e", "I", "oo", "Infinity")
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.op, (ast.UAdd, ast.USub)) and _expression(node.operand, symbolic)
    if isinstance(node, ast.BinOp):
        return (isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow))
                and _expression(node.left, symbolic) and _expression(node.right, symbolic))
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and (symbolic or node.func.id in _FUNCTIONS) and bool(node.args)
            and not node.keywords and all(_expression(arg, symbolic) for arg in node.args))


def _check(spec, value):
    kind = spec["type"]
    if not isinstance(value, str) or not value.strip():
        return "expected a nonempty answer string"
    value = value.strip()
    if kind in ("choice", "multiple_choice"):
        labels = {label.strip().casefold() for label in spec["choices"]}
        token = value.casefold()
        if labels in ({"true", "false"}, {"t", "f"}) and token in {"true", "false", "t", "f"}:
            return
        if token in labels:
            return
        if kind == "multiple_choice":
            selected = re.split(r"\s*(?:,|\band\b)\s*", token)
            if len(selected) == 1 and all(len(label) == 1 for label in labels):
                selected = list(token)
            if set(selected) <= labels and len(selected) == len(set(selected)):
                return
        return "expected one of the allowed choices"
    if kind == "equation":
        sides = re.split(r"(?<![<>=!])==?(?!=)", value)
        if len(sides) != 2 or any(_check({"type": "expression"}, side) for side in sides):
            return "expected an equation with two sides"
        return
    if kind == "interval":
        if value[0] not in "([" or value[-1] not in ")]":
            return "expected an interval"
        return _check({"type": "vector", "length": 2}, "(" + value[1:-1] + ")")
    if value.casefold() in {"none", "dne", "undefined"} and kind in ("scalar", "expression"):
        return
    try:
        node = ast.parse(value.replace("^", "**"), mode="eval").body
        if kind in ("scalar", "expression"):
            if not _expression(node, kind == "expression"):
                return f"expected {kind}"
            return
        containers = (ast.Tuple, ast.List)
        if kind == "unordered_list":
            containers += (ast.Set,)
        if not isinstance(node, containers):
            return f"expected {kind}"
        if "length" in spec and len(node.elts) != spec["length"]:
            return f"expected {kind} length {spec['length']}, got {len(node.elts)}"
        for item in node.elts:
            if kind == "unordered_list" and isinstance(item, (ast.Tuple, ast.List)):
                if all(_expression(part) for part in item.elts):
                    continue
            if not _expression(item):
                return f"invalid {kind} element"
    except (SyntaxError, ValueError, RecursionError):
        return f"invalid {kind} syntax"


def _math_value(value):
    return any(_check({"type": kind}, value) is None for kind in ("expression", "unordered_list", "interval", "equation"))


def _check_flexible(spec, value):
    # the schema is the Modeler's guess: a bad spec or a well-formed value of another shape is not rejected
    if not isinstance(spec, dict) or validate_schema([spec], 1):
        return None if _math_value(value) else "expected a math value"
    error = _check(spec, value)
    if error == f"expected {spec['type']}" and _math_value(value):
        return None
    return error


def validate_answers(schema, answers) -> list[str]:
    if not isinstance(answers, list):
        return ["ANSWERS must be a list"]
    if not isinstance(schema, list):
        return ["blank_schema must be a list"]
    errors = []
    if len(answers) != len(schema):
        errors.append(f"ANSWERS has {len(answers)} entries, expected {len(schema)}")
    for i, (spec, value) in enumerate(zip(schema, answers), 1):
        error = _check_flexible(spec, value)
        if error:
            errors.append(f"Blank {i}: {error}")
    return errors
