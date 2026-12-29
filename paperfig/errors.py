class PaperFigError(Exception):
    """Base error. Messages are meant to be shown to the user verbatim."""


class BlueprintError(PaperFigError):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("blueprint has %d problem(s):\n- " % len(self.problems) + "\n- ".join(self.problems))


def schema_fault(err) -> str:
    """A JSON-schema error in one line that says the limit; the library's own prints the whole value and no number."""
    v, limit = err.instance, err.validator_value
    if err.validator in ("maxLength", "minLength"):
        return f"{str(v)[:80]!r} has {len(v)} characters, {'at most' if err.validator == 'maxLength' else 'at least'} {limit}"
    if err.validator in ("maxItems", "minItems"):
        return f"{len(v)} entries, {'at most' if err.validator == 'maxItems' else 'at least'} {limit}"
    return err.message


class LayoutError(PaperFigError):
    pass


class RouteError(PaperFigError):
    def __init__(self, edge_id, detail=""):
        self.edge_id = edge_id
        super().__init__(f"no orthogonal route found for edge '{edge_id}'" + (f": {detail}" if detail else ""))


class ExportError(PaperFigError):
    pass


class StyleError(PaperFigError):
    pass
