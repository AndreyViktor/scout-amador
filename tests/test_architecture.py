"""The dependency rule in docs/architecture.md, checked on the real imports."""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parents[1] / "src" / "scout_amador"
COMPOSERS = {"pipeline", "cli"}
MODULES = sorted(p.name for p in PACKAGE.iterdir() if p.is_dir() and p.name != "__pycache__")


def imported_modules(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            depth = len(path.relative_to(PACKAGE).parts)
            if node.level >= depth > 0 and node.level:
                names = [f"scout_amador.{node.module or a.name}" for a in node.names]
            elif not node.level:
                names = [f"{node.module}.{a.name}" for a in node.names]
        found |= {n.split(".")[1] for n in names if n.startswith("scout_amador.")}
    return found & set(MODULES)


@pytest.mark.parametrize("module", [m for m in MODULES if m not in COMPOSERS])
def test_module_imports_only_core(module: str):
    allowed = {module} if module == "core" else {module, "core"}
    for path in (PACKAGE / module).rglob("*.py"):
        assert imported_modules(path) <= allowed, path


def test_pipeline_does_not_import_the_cli():
    for path in (PACKAGE / "pipeline").rglob("*.py"):
        assert "cli" not in imported_modules(path), path
