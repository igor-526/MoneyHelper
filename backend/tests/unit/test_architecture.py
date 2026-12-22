import ast
import importlib
import inspect
import pkgutil
import sys
import textwrap
import types
import typing
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import BaseModel

SRC = Path(__file__).resolve().parents[2] / "src"
FAKES = Path(__file__).resolve().parents[1] / "fakes"
UNIT = Path(__file__).resolve().parent
TEST_INFRASTRUCTURE_TESTS = {Path("test_architecture.py"), Path("test_testing_settings.py")}
PACKAGES = {
    "core.entities",
    "core.exceptions",
    "core.services",
    "core.strategies",
    "models",
    "repositories",
    "middlewares",
}
PROTOCOL_PACKAGES = {"core.protocols.repositories", "core.protocols.strategies", "core.protocols.utils"}
SQL_PACKAGES = {"repositories", "models"}
SQL_DRIVERS = {"sqlalchemy", "asyncpg"}
SQL_ALLOWED_IMPORTS = {
    ("sqlalchemy.ext.asyncio", None),
    ("sqlalchemy", (Path("utils/basemodel.py"), "MetaData")),
}
SQL_CALLS = {"execute", "exec_driver_sql", "run_sync", "scalar", "scalars"}
DEPENDENCY_PACKAGES = ("core.services", "core.strategies")
DESCRIBED_MODULES = ("core.entities", "core.schemas", "core.schemas.api", "settings")


@pytest.fixture(scope="module")
def modules() -> dict[Path, ast.Module]:
    return {
        path.relative_to(SRC): ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for path in SRC.rglob("*.py")
        if "migration" not in path.parts
    }


def _imports(tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            yield node.module


def test_layer_dependencies(modules: dict[Path, ast.Module]) -> None:
    forbidden = {
        "core": {
            "api",
            "depends",
            "middlewares",
            "models",
            "repositories",
            "settings",
            "utils",
            "fastapi",
            "starlette",
            "sqlalchemy",
        },
        "api": {"models", "repositories", "settings", "sqlalchemy"},
        "repositories": {"api", "depends", "fastapi"},
    }
    for path, tree in modules.items():
        layer = path.parts[0]
        for module in _imports(tree):
            assert module.split(".")[0] not in forbidden.get(layer, set()), (path, module)
        if layer != "repositories":
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    assert ast.unparse(node.func) not in {"select", "sa.select", "sqlalchemy.select"}, (
                        path,
                        node.lineno,
                    )


def test_composition_root(modules: dict[Path, ast.Module]) -> None:
    factories = {
        Path("core/services"): Path("depends/services.py"),
        Path("repositories"): Path("depends/repositories.py"),
    }
    constructors = {
        node.name: factories[path.parent]
        for path, tree in modules.items()
        if path.parent in factories
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name.endswith(("Service", "Repository"))
    }
    for path, tree in modules.items():
        if path != factories[Path("repositories")]:
            assert "repositories" not in set(_imports(tree)), path
        aliases = {
            alias.asname: alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
            if alias.asname
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = ast.unparse(node.func).split(".")[-1]
                factory = constructors.get(aliases.get(name, name))
                assert factory is None or path == factory, (path, node.lineno, name, factory)


def test_settings_readers(modules: dict[Path, ast.Module]) -> None:
    readers = {Path("main.py"), Path("settings.py"), Path("depends/utils.py")}
    for path, tree in modules.items():
        if path in readers or path.parts[0] == "utils":
            continue
        assert "settings" not in set(_imports(tree)), path


def test_package_imports(modules: dict[Path, ast.Module]) -> None:
    for path, tree in modules.items():
        for module in _imports(tree):
            if module.startswith("core.protocols.") or module == "core.protocols":
                assert module in PROTOCOL_PACKAGES, (path, module)
            if module.startswith("core.schemas."):
                assert module == "core.schemas.api", (path, module)
            assert not any(module.startswith(package + ".") for package in PACKAGES), (path, module)


def _sql_import_allowed(path: Path, module: str, name: str | None) -> bool:
    return (module, None) in SQL_ALLOWED_IMPORTS or (module, (path, name)) in SQL_ALLOWED_IMPORTS


def test_sql_lives_in_repositories(modules: dict[Path, ast.Module]) -> None:
    for path, tree in modules.items():
        if path.parts[0] in SQL_PACKAGES:
            continue
        for node in ast.walk(tree):
            imported: list[tuple[str, str | None]]
            if isinstance(node, ast.Import):
                imported = [(alias.name, None) for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                imported = [(node.module, alias.name) for alias in node.names]
            else:
                continue
            for module, name in imported:
                if module.split(".")[0] in SQL_DRIVERS:
                    assert _sql_import_allowed(path, module, name), (path, module, name)
        calls = {
            node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        assert not calls & SQL_CALLS, path


def _dependency_classes() -> Iterator[type]:
    for name in DEPENDENCY_PACKAGES:
        package = importlib.import_module(name)
        for info in pkgutil.iter_modules(package.__path__, name + "."):
            module = importlib.import_module(info.name)
            for _, cls in inspect.getmembers(module, inspect.isclass):
                if cls.__module__ == module.__name__ and "__init__" in cls.__dict__:
                    yield cls


def _protocol_dependencies(cls: type, tree: ast.ClassDef) -> dict[str, type]:
    init = next((node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "__init__"), None)
    if init is None:
        return {}
    hints = typing.get_type_hints(vars(cls)["__init__"])
    dependencies: dict[str, type] = {}
    for node in ast.walk(init):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) and node.value.id in hints:
            hint = hints[node.value.id]
            options = typing.get_args(hint) if isinstance(hint, types.UnionType) else (hint,)
            protocols = [option for option in options if typing.is_protocol(option)]
            for target in node.targets:
                if protocols and isinstance(target, ast.Attribute):
                    dependencies[target.attr] = protocols[0]
    return dependencies


def test_dependencies_use_whole_protocol() -> None:
    violations: list[str] = []
    for cls in _dependency_classes():
        tree = ast.parse(textwrap.dedent(inspect.getsource(cls))).body[0]
        assert isinstance(tree, ast.ClassDef)
        dependencies = _protocol_dependencies(cls, tree)
        used: dict[str, set[str]] = {attr: set() for attr in dependencies}
        delegated: set[str] = set()
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute) or not isinstance(node.ctx, ast.Load):
                continue
            if not isinstance(node.value, ast.Name) or node.value.id != "self" or node.attr not in dependencies:
                continue
            parent = parents[node]
            if isinstance(parent, ast.Attribute) and parent.value is node:
                used[node.attr].add(parent.attr)
            elif isinstance(parent, (ast.Call, ast.keyword)):
                delegated.add(node.attr)
        for attr, protocol in dependencies.items():
            unused = typing.get_protocol_members(protocol) - used[attr]
            if attr not in delegated and unused:
                violations.append(f"{cls.__qualname__}.{attr}: {protocol.__name__} не использует {sorted(unused)}")
    assert not violations, "\n".join(sorted(violations))


def test_service_and_repository_modules(modules: dict[Path, ast.Module]) -> None:
    suffixes = {Path("core/services"): "service", Path("repositories"): "repository"}
    for path, tree in modules.items():
        if path.parent not in suffixes or path.name == "__init__.py":
            continue
        assert path.stem.endswith("_" + suffixes[path.parent]), path
        public = [node.name for node in tree.body if isinstance(node, ast.ClassDef) and not node.name.startswith("_")]
        assert public == [path.stem.title().replace("_", "")], path
        if path.parent == Path("core/services"):
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    assert node.name.startswith("_"), (path, node.name)


def test_protocols_are_grouped_by_kind(modules: dict[Path, ast.Module]) -> None:
    for path, tree in modules.items():
        in_protocols = path.parts[:2] == ("core", "protocols")
        if in_protocols and path.name != "__init__.py":
            assert ".".join(path.parent.parts) in PROTOCOL_PACKAGES, path
            suffix = "_repository_protocol" if path.parent.name == "repositories" else "_protocol"
            assert path.stem.endswith(suffix), path
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                protocol = any(ast.unparse(base) in {"Protocol", "typing.Protocol"} for base in node.bases)
                assert protocol == in_protocols == node.name.endswith("Protocol"), (path, node.name)


def test_schema_layout(modules: dict[Path, ast.Module]) -> None:
    assert not (SRC / "api/schemas").exists()
    for path in modules:
        if path.parts[:2] == ("core", "schemas"):
            assert path.name in {"__init__.py", "baseschema.py"} or path.parent in {
                Path("core/schemas/api"),
                Path("core/schemas/projections"),
            }, path


def test_fakes_follow_protocol_modules() -> None:
    protocols = {path.stem.removesuffix("_protocol") for path in (SRC / "core/protocols").rglob("*_protocol.py")}
    for path in FAKES.glob("*.py"):
        assert path.name == "__init__.py" or path.stem in protocols, path


def test_unit_tests_mirror_src() -> None:
    for path in UNIT.rglob("test_*.py"):
        relative = path.relative_to(UNIT)
        if relative not in TEST_INFRASTRUCTURE_TESTS:
            assert (SRC / relative.parent / relative.name.removeprefix("test_")).exists(), relative


def _pydantic_models() -> Iterator[type[BaseModel]]:
    for name in DESCRIBED_MODULES:
        importlib.import_module(name)
    utils = importlib.import_module("utils")
    for module in pkgutil.iter_modules(utils.__path__, "utils."):
        importlib.import_module(module.name)
    pending: list[type[BaseModel]] = [BaseModel]
    seen: set[type[BaseModel]] = set()
    while pending:
        for subclass in pending.pop().__subclasses__():
            if subclass not in seen:
                seen.add(subclass)
                pending.append(subclass)
    for model in seen:
        module_file = getattr(sys.modules.get(model.__module__), "__file__", None)
        is_parametrized = model.__pydantic_generic_metadata__["origin"] is not None
        if module_file is not None and Path(module_file).is_relative_to(SRC) and not is_parametrized:
            yield model


def test_model_descriptions() -> None:
    violations: list[str] = []
    for model in _pydantic_models():
        name = f"{model.__module__}.{model.__qualname__}"
        if not (model.__dict__.get("__doc__") or "").strip():
            violations.append(f"{name}: нет docstring")
        violations.extend(
            f"{name}.{field}: нет description"
            for field in inspect.get_annotations(model)
            if field in model.model_fields and not (model.model_fields[field].description or "").strip()
        )
    assert not violations, "\n".join(sorted(violations))
