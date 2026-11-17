import ast
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent / "src" / "harvester_api"

FORBIDDEN = {
    "domain": ("integrations", "features", "web", "deps", "settings"),
    "integrations": ("features", "web", "deps"),
    "web": ("features", "integrations", "deps"),
}


def _imported_roots(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text())
    depth = len(path.relative_to(ROOT).parts) - 1
    roots: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.level == 0:
            continue
        if node.level != depth + 1:
            continue
        if node.module:
            roots.add(node.module.split(".")[0])
        else:
            roots.update(alias.name for alias in node.names)
    return roots


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_does_not_import_upwards(layer: str) -> None:
    violations = [
        f"{path.relative_to(ROOT)} imports {root}"
        for path in sorted((ROOT / layer).rglob("*.py"))
        for root in _imported_roots(path)
        if root in FORBIDDEN[layer]
    ]
    assert not violations, "layering violations:\n" + "\n".join(violations)


def test_every_package_has_an_init() -> None:
    missing = [
        str(d.relative_to(ROOT))
        for d in ROOT.rglob("*")
        if d.is_dir()
        and d.name != "__pycache__"
        and any(p.suffix == ".py" for p in d.iterdir())
        and not (d / "__init__.py").exists()
    ]
    assert not missing, f"packages without __init__.py: {missing}"
