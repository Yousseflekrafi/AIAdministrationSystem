"""Build the minimal context an LLM needs for one request.

Input is the set of resources *already filtered* by the permission engine for the
current user: resource names, the fields they may use, and the operations they may
perform. Connection details, credentials, hidden columns, other tenants' resources,
and raw database schema never reach this module, so they cannot reach a prompt.
"""

from dataclasses import dataclass, field

from app.resources.models import Operation


@dataclass(frozen=True)
class FieldContext:
    name: str
    data_type: str
    filterable: bool = True
    editable: bool = False
    operators: tuple[str, ...] = ()
    # A few existing values of a categorical column, so "pro customers" maps to the
    # stored spelling. Only values the user may already read are ever included.
    examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResourceContext:
    name: str
    label: str
    operations: frozenset[Operation]
    fields: tuple[FieldContext, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class AIContext:
    project_name: str
    resources: tuple[ResourceContext, ...]
    today: str  # ISO date, so relative dates ("this month") resolve deterministically

    def render(self) -> str:
        lines = [
            f"Project: {_clean(self.project_name)}",
            f"Today: {self.today}",
            "",
            "Allowed resources:",
        ]
        if not self.resources:
            lines.append("(none)")
        for res in self.resources:
            ops = ", ".join(op.value for op in Operation if op in res.operations) or "none"
            lines.append("")
            lines.append(f"resource {_clean(res.name)} ({_clean(res.label)})")
            lines.append(f"  operations: {ops}")
            for f in res.fields:
                flags = []
                if f.filterable:
                    flags.append("filterable")
                if f.editable:
                    flags.append("editable")
                suffix = f" [{', '.join(flags)}]" if flags else ""
                if f.operators:
                    suffix += f" operators: {', '.join(f.operators)}"
                if f.examples:
                    quoted = ", ".join(f'"{_clean(v)[:40]}"' for v in f.examples)
                    suffix += f" values: {quoted}"
                lines.append(f"  - {_clean(f.name)}: {_clean(f.data_type)}{suffix}")
        return "\n".join(lines)


def _clean(value: str) -> str:
    """Names are configuration, but still keep them to one short line."""
    return " ".join(value.split())[:120]
