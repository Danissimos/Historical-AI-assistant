from pathlib import Path
import re

from .analyzer import ModuleInfo


def make_id(module_name: str) -> str:
    return "M_" + re.sub(r"\W+", "_", module_name)


def generate_dependency_diagram(
    modules: dict[str, ModuleInfo],
    output: Path,
):
    lines = [
        "flowchart LR",
    ]

    module_names = set(modules)

    # Создаём узлы.
    for name in sorted(module_names):
        node_id = make_id(name)
        lines.append(f'{node_id}["{name}"]')

    # Создаём связи.
    edges = set()

    for name, module in modules.items():

        source_id = make_id(name)

        for imported in module.imports:

            # Ищем наиболее точное совпадение.
            candidates = [
                candidate
                for candidate in module_names
                if imported == candidate
                or imported.startswith(candidate + ".")
            ]

            if not candidates:
                continue

            target = max(candidates, key=len)

            if target == name:
                continue

            target_id = make_id(target)

            edges.add((source_id, target_id))

    for source_id, target_id in sorted(edges):
        lines.append(f"{source_id} --> {target_id}")

    output.parent.mkdir(parents=True, exist_ok=True)

    output.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )