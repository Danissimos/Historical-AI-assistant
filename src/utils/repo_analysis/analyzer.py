from __future__ import annotations

import ast
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class ClassInfo:
    name: str
    module: str
    bases: list[str] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)


@dataclass
class ModuleInfo:
    name: str
    imports: set[str] = field(default_factory=set)
    classes: list[ClassInfo] = field(default_factory=list)


class PythonAnalyzer:

    def __init__(self, source_dir: Path):
        self.source_dir = source_dir
        self.modules: dict[str, ModuleInfo] = {}

    def resolve_imports(self, node: ast.AST, module_name: str) -> set[str]:
        imports = set()

        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)

        elif isinstance(node, ast.ImportFrom):

            # Абсолютный импорт.
            if node.level == 0:
                if node.module:
                    imports.add(node.module)

            # Относительный импорт.
            else:
                parts = module_name.split(".")

                # Определяем пакет текущего модуля.
                if parts[-1] == "__init__":
                    package = parts[:-1]
                else:
                    package = parts[:-1]

                # level=1 — текущий пакет.
                # level=2 — родительский пакет.
                base = package[:len(package) - node.level + 1]

                if node.module:
                    imported_module = ".".join(base + node.module.split("."))
                    imports.add(imported_module)

                else:
                    for alias in node.names:
                        imports.add(".".join(base + [alias.name]))

        return imports

    def analyze(self):
        for path in self.source_dir.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue

            relative = path.relative_to(self.source_dir.parent)

            module_name = ".".join(relative.with_suffix("").parts)

            if module_name.endswith(".__init__"):
                module_name = module_name[:-9]

            try:
                source = path.read_text(encoding="utf-8-sig")
                tree = ast.parse(source)
            except (SyntaxError, UnicodeDecodeError) as exc:
                print(f"[WARNING] Cannot parse {path}: {exc}")
                continue

            module = ModuleInfo(name=module_name)

            module = ModuleInfo(name=module_name)

            for node in ast.walk(tree):

                # Обрабатываем импорты.
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    module.imports.update(
                        self.resolve_imports(node, module_name)
                    )

                # Обрабатываем классы.
                elif isinstance(node, ast.ClassDef):
                    class_info = ClassInfo(
                        name=node.name,
                        module=module_name,
                        bases=[
                            ast.unparse(base)
                            for base in node.bases
                        ],
                        methods=[
                            item.name
                            for item in node.body
                            if isinstance(
                                item,
                                (ast.FunctionDef, ast.AsyncFunctionDef)
                            )
                        ],
                    )

                    module.classes.append(class_info)

            self.modules[module_name] = module

        return self.modules