import ast
import pathlib

import pytest

PACKAGE = "harvester_api"
ROOT = pathlib.Path(__file__).resolve().parent.parent / "src" / PACKAGE

FORBIDDEN = {
    "domain": ("integrations", "features", "web", "deps", "settings"),
    "integrations": ("features", "web", "deps"),
    "web": ("features", "integrations", "deps"),
}


def _imported_roots(path: pathlib.Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules = [f"{node.module}.{alias.name}" for alias in node.names]
        else:
            continue
        roots.update(module.split(".")[1] for module in modules if module.startswith(f"{PACKAGE}."))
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
