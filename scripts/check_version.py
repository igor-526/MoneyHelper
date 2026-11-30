import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def main() -> None:
    project = tomllib.loads(read("backend/pyproject.toml"))["project"]
    version = project["version"]
    lock = tomllib.loads(read("backend/uv.lock"))
    backend_lock_versions = [
        package["version"]
        for package in lock["package"]
        if package["name"] == project["name"] and package["source"] == {"virtual": "."}
    ]
    frontend_lock = json.loads(read("frontend/package-lock.json"))
    releases = re.findall(
        r"^## \[(\d+\.\d+\.\d+)\] — \d{4}-\d{2}-\d{2}$",
        read("CHANGELOG.md"),
        re.MULTILINE,
    )
    versions = {
        "backend/uv.lock": backend_lock_versions,
        "frontend/package.json": [json.loads(read("frontend/package.json"))["version"]],
        "frontend/package-lock.json": [
            frontend_lock["version"],
            frontend_lock["packages"][""]["version"],
        ],
        "CHANGELOG.md": releases[:1],
    }
    errors = []

    def check(path: str, actual: str | None) -> None:
        if actual != version:
            errors.append(
                f"{path}: ожидается версия {version}, найдено {actual or 'пусто'}"
            )

    for path, values in versions.items():
        expected_count = 2 if path == "frontend/package-lock.json" else 1
        if len(values) != expected_count:
            errors.append(
                f"{path}: ожидается {expected_count} записей о версии, найдено {len(values)}"
            )
        for value in values:
            check(path, value)

    for component in ("backend", "frontend"):
        path = f"{component}/.helm/Chart.yaml"
        chart = read(path)
        for key in ("version", "appVersion"):
            match = re.search(rf"^{key}:[ \t]+(.+)$", chart, re.MULTILINE)
            check(f"{path} ({key})", match[1].strip().strip("\"'") if match else None)

    if errors:
        raise SystemExit("\n".join(errors))

    print(f"Версия MoneyHelper согласована: {version}")


if __name__ == "__main__":
    main()
