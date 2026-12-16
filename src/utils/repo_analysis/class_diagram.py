
from __future__ import annotations

import ast
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .analyzer import ModuleInfo


# ============================================================
# Data models
# ============================================================

@dataclass
class ClassRecord:
    module: str
    name: str
    node: ast.ClassDef
    methods: list[str] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, str]:
        return self.module, self.name

    @property
    def subsystem(self) -> str:
        return get_subsystem(self.module)


@dataclass
class FunctionRecord:
    module: str
    name: str
    node: ast.FunctionDef | ast.AsyncFunctionDef

    @property
    def key(self) -> tuple[str, str]:
        return self.module, self.name

    @property
    def subsystem(self) -> str:
        return get_subsystem(self.module)


@dataclass
class ImportInfo:
    # local name -> (kind, module, object name)
    # kind: "class", "function", "module"
    symbols: dict[str, tuple[str, str, str | None]] = field(
        default_factory=dict
    )


# ============================================================
# Paths and identifiers
# ============================================================

def get_project_root() -> Path:
    """
    class_diagram.py:
    src/utils/repo_analysis/class_diagram.py

    Project root is three levels above repo_analysis.
    """
    return Path(__file__).resolve().parents[3]


def get_module_path(module_name: str) -> Path:
    project_root = get_project_root()
    relative_path = Path(*module_name.split("."))

    file_path = project_root / relative_path.with_suffix(".py")

    if file_path.exists():
        return file_path

    package_path = project_root / relative_path / "__init__.py"

    if package_path.exists():
        return package_path

    return file_path


def make_id(module: str, object_name: str, prefix: str = "C") -> str:
    raw = f"{module}_{object_name}"
    return prefix + "_" + re.sub(r"\W+", "_", raw)


def get_subsystem(module_name: str) -> str:
    parts = module_name.split(".")

    if len(parts) >= 2 and parts[0] == "src":
        return parts[1]

    return parts[0]


def mermaid_label(value: str) -> str:
    """Escape characters that may break a Mermaid label."""
    return value.replace("\\", "\\\\").replace('"', '\\"')


# ============================================================
# Module and AST collection
# ============================================================

def collect_module_trees(modules):
    """
    Reads project modules and parses their AST.

    Supports:
      - list[str]
      - list[ModuleInfo]
    """
    trees = {}

    for module in modules:
        module_name = (
            module if isinstance(module, str)
            else module.name
        )

        path = get_module_path(module_name)

        if not path.exists():
            print(f"[WARNING] Source file not found: {path}")
            continue

        try:
            source = path.read_text(encoding="utf-8-sig")
            trees[module_name] = ast.parse(
                source,
                filename=str(path),
            )

        except (SyntaxError, UnicodeDecodeError, OSError) as exc:
            print(f"[WARNING] Cannot parse {path}: {exc}")

    return trees


def collect_records(trees):
    classes: dict[tuple[str, str], ClassRecord] = {}
    functions: dict[tuple[str, str], FunctionRecord] = {}

    for module_name, tree in trees.items():
        for node in tree.body:

            if isinstance(node, ast.ClassDef):
                methods = [
                    item.name
                    for item in node.body
                    if isinstance(
                        item,
                        (ast.FunctionDef, ast.AsyncFunctionDef)
                    )
                ]

                record = ClassRecord(
                    module=module_name,
                    name=node.name,
                    node=node,
                    methods=methods,
                )

                classes[record.key] = record

            elif isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                record = FunctionRecord(
                    module=module_name,
                    name=node.name,
                    node=node,
                )

                functions[record.key] = record

    return classes, functions


# ============================================================
# Import resolution
# ============================================================

def resolve_relative_module(
    current_module: str,
    imported_module: str | None,
    level: int,
) -> str:
    """
    Resolves relative imports.

    Example:
        current: src.data_processing.wikipedia.parser
        from .extractor import Extractor

    Result:
        src.data_processing.wikipedia.extractor
    """
    if level == 0:
        return imported_module or ""

    package_parts = current_module.split(".")[:-1]

    # level=1 means current package
    remove_count = level - 1

    if remove_count:
        package_parts = package_parts[:-remove_count]

    if imported_module:
        package_parts.extend(imported_module.split("."))

    return ".".join(package_parts)


def collect_imports(trees, classes, functions):
    """
    Creates import maps for project-owned symbols only.

    Imports from external libraries are ignored because their
    modules/classes/functions are absent from our project index.
    """
    project_modules = set(trees)

    class_index = defaultdict(list)
    function_index = defaultdict(list)

    for module_name, class_name in classes:
        class_index[(module_name, class_name)].append(
            (module_name, class_name)
        )

    for module_name, function_name in functions:
        function_index[(module_name, function_name)].append(
            (module_name, function_name)
        )

    import_maps: dict[str, ImportInfo] = {}

    for module_name, tree in trees.items():
        info = ImportInfo()

        for node in ast.walk(tree):

            if isinstance(node, ast.ImportFrom):
                target_module = resolve_relative_module(
                    module_name,
                    node.module,
                    node.level,
                )

                for alias in node.names:
                    if alias.name == "*":
                        continue

                    local_name = alias.asname or alias.name

                    # Imported class
                    if (target_module, alias.name) in classes:
                        info.symbols[local_name] = (
                            "class",
                            target_module,
                            alias.name,
                        )

                    # Imported function
                    elif (target_module, alias.name) in functions:
                        info.symbols[local_name] = (
                            "function",
                            target_module,
                            alias.name,
                        )

                    # Imported project submodule
                    else:
                        submodule = f"{target_module}.{alias.name}"

                        if submodule in project_modules:
                            info.symbols[local_name] = (
                                "module",
                                submodule,
                                None,
                            )

            elif isinstance(node, ast.Import):
                for alias in node.names:
                    imported_name = alias.name

                    if alias.asname:
                        local_name = alias.asname

                        if imported_name in project_modules:
                            info.symbols[local_name] = (
                                "module",
                                imported_name,
                                None,
                            )
                    else:
                        # Python's `import a.b` binds `a`.
                        root_name = imported_name.split(".")[0]

                        if root_name in project_modules:
                            info.symbols[root_name] = (
                                "module",
                                root_name,
                                None,
                            )

        import_maps[module_name] = info

    return import_maps


# ============================================================
# Symbol resolution
# ============================================================

def resolve_module_attribute(
    module_name: str,
    attribute: str,
    classes,
    functions,
):
    """Resolves module.attribute to a project class or function."""
    class_key = (module_name, attribute)

    if class_key in classes:
        return "class", class_key

    function_key = (module_name, attribute)

    if function_key in functions:
        return "function", function_key

    return None


def resolve_dotted_symbol(
    expression: ast.expr,
    current_module: str,
    import_info: ImportInfo,
    classes,
    functions,
):
    """
    Resolves:
        ImportedClass
        ImportedFunction
        module.function
        module.Class
        module_alias.function
        package.subpackage.function
    """
    try:
        parts = ast.unparse(expression).split(".")
    except Exception:
        return None

    if not parts:
        return None

    first_name = parts[0]
    imported = import_info.symbols.get(first_name)

    # Imported class/function:
    # from module import Class as Alias
    if imported:
        kind, target_module, object_name = imported

        if kind in {"class", "function"}:
            if len(parts) == 1:
                return kind, (target_module, object_name)

            return None

        # Imported module:
        # import module as alias
        module_name = target_module

        if len(parts) > 1:
            attribute = ".".join(parts[1:])

            # First check whether the full attribute path
            # is itself a project submodule.
            candidate_module = f"{module_name}.{attribute}"

            if candidate_module in {
                key[0] for key in classes
            } | {
                key[0] for key in functions
            }:
                return "module", candidate_module

            # Then check a direct class/function attribute.
            if "." not in attribute:
                return resolve_module_attribute(
                    module_name,
                    attribute,
                    classes,
                    functions,
                )

        return "module", module_name

    # Local class/function in the current module.
    if len(parts) == 1:
        local_class = (current_module, first_name)

        if local_class in classes:
            return "class", local_class

        local_function = (current_module, first_name)

        if local_function in functions:
            return "function", local_function

    # Support `import src.package.module` without alias:
    # Python binds `src`, but the expression may be
    # `src.package.module.function`.
    dotted = ".".join(parts)

    project_module_names = {
        key[0] for key in classes
    } | {
        key[0] for key in functions
    }

    for candidate_module in sorted(
        project_module_names,
        key=len,
        reverse=True,
    ):
        prefix = candidate_module + "."

        if dotted.startswith(prefix):
            attribute = dotted[len(prefix):]

            if "." not in attribute:
                return resolve_module_attribute(
                    candidate_module,
                    attribute,
                    classes,
                    functions,
                )

    return None


# ============================================================
# Type inference for object attributes
# ============================================================

def annotation_name(annotation: ast.expr | None) -> str | None:
    if annotation is None:
        return None

    if isinstance(annotation, ast.Name):
        return annotation.id

    if isinstance(annotation, ast.Attribute):
        return annotation.attr

    if isinstance(annotation, ast.Subscript):
        return annotation_name(annotation.value)

    return None


def resolve_type_name(
    type_name: str | None,
    current_module: str,
    import_info: ImportInfo,
    classes,
):
    if not type_name:
        return None

    imported = import_info.symbols.get(type_name)

    if imported and imported[0] == "class":
        return imported[1], imported[2]

    local_key = (current_module, type_name)

    if local_key in classes:
        return local_key

    # Resolve a unique project class by name.
    matches = [
        key for key in classes
        if key[1] == type_name
    ]

    if len(matches) == 1:
        return matches[0]

    return None


def collect_self_attributes(
    class_record: ClassRecord,
    current_module: str,
    import_info: ImportInfo,
    classes,
):
    """
    Finds attributes such as:

        self.extractor = WikipediaExtractor()
        self.extractor: WikipediaExtractor
    """
    result = {}

    for node in ast.walk(class_record.node):

        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                ):
                    if (
                        isinstance(node.value, ast.Call)
                    ):
                        resolved = resolve_dotted_symbol(
                            node.value.func,
                            current_module,
                            import_info,
                            classes,
                            {},
                        )

                        if resolved and resolved[0] == "class":
                            result[target.attr] = resolved[1]

        elif isinstance(node, ast.AnnAssign):
            target = node.target

            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
            ):
                type_name = annotation_name(node.annotation)

                resolved = resolve_type_name(
                    type_name,
                    current_module,
                    import_info,
                    classes,
                )

                if resolved:
                    result[target.attr] = resolved

    return result


# ============================================================
# Call collection
# ============================================================

def collect_scope_calls(
    scope_node,
    caller_key,
    current_module,
    import_info,
    classes,
    functions,
    self_attributes=None,
):
    """
    Finds actual calls to project-owned classes/functions.

    Supported examples:

        Extractor.extract()
        clean_text()
        cleaner.clean_text()
        self.extractor.extract()
        extractor.extract()  # if type is known
    """
    relationships = defaultdict(set)

    local_types = {}
    self_attributes = self_attributes or {}

    # Method/function argument annotations.
    args = []

    if isinstance(
        scope_node,
        (ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        args = (
            scope_node.args.posonlyargs
            + scope_node.args.args
            + scope_node.args.kwonlyargs
        )

    for arg in args:
        type_name = annotation_name(arg.annotation)

        resolved = resolve_type_name(
            type_name,
            current_module,
            import_info,
            classes,
        )

        if resolved:
            local_types[arg.arg] = resolved

    # Local assignments:
    # extractor = WikipediaExtractor()
    # extractor: WikipediaExtractor
    for node in ast.walk(scope_node):

        if isinstance(node, ast.Assign):
            if isinstance(node.value, ast.Call):
                resolved = resolve_dotted_symbol(
                    node.value.func,
                    current_module,
                    import_info,
                    classes,
                    functions,
                )

                if resolved and resolved[0] == "class":
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            local_types[target.id] = resolved[1]

        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name):
                resolved = resolve_type_name(
                    annotation_name(node.annotation),
                    current_module,
                    import_info,
                    classes,
                )

                if resolved:
                    local_types[node.target.id] = resolved

    # Analyze calls.
    for node in ast.walk(scope_node):
        if not isinstance(node, ast.Call):
            continue

        func = node.func
        resolved = None

        # Direct call:
        # clean_text()
        # Extractor()
        if isinstance(func, ast.Name):
            resolved = resolve_dotted_symbol(
                func,
                current_module,
                import_info,
                classes,
                functions,
            )

        # Attribute call:
        # cleaner.clean_text()
        # Extractor.extract()
        # self.extractor.extract()
        # extractor.extract()
        elif isinstance(func, ast.Attribute):

            receiver = func.value

            # self.attribute.method()
            if (
                isinstance(receiver, ast.Attribute)
                and isinstance(receiver.value, ast.Name)
                and receiver.value.id == "self"
            ):
                target_class = self_attributes.get(receiver.attr)

                if target_class:
                    resolved = ("class", target_class)

            # variable.method()
            elif isinstance(receiver, ast.Name):
                target_class = local_types.get(receiver.id)

                if target_class:
                    resolved = ("class", target_class)

            # ImportedClass.method()
            # module_alias.function()
            # module.Class.method() is intentionally
            # not treated as a class method unless the
            # class itself is resolved.
            if resolved is None:
                resolved = resolve_dotted_symbol(
                    receiver,
                    current_module,
                    import_info,
                    classes,
                    functions,
                )

        if not resolved:
            continue

        target_kind, target_key = resolved

        # Do not create self-relations.
        if target_key == caller_key:
            continue

        # Only project classes and functions can reach here.
        if target_kind == "class" and target_key in classes:
            label = (
                f"{func.attr}()"
                if isinstance(func, ast.Attribute)
                else "creates instance"
            )

            relationships[("class", target_key)].add(label)

        elif target_kind == "function" and target_key in functions:
            label = (
                func.attr + "()"
                if isinstance(func, ast.Attribute)
                else "calls"
            )

            relationships[("function", target_key)].add(label)

    return relationships


def collect_relationships(trees, classes, functions, import_maps):
    """
    Builds relationships between:
      - class -> class
      - class -> function
      - function -> class
      - function -> function
    """
    relationships = defaultdict(lambda: defaultdict(set))

    for class_key, class_record in classes.items():
        module_name = class_record.module
        import_info = import_maps[module_name]

        self_attributes = collect_self_attributes(
            class_record,
            module_name,
            import_info,
            classes,
        )

        # Each class method is an individual scope,
        # but the caller node is the class itself.
        for method in class_record.node.body:
            if not isinstance(
                method,
                (ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                continue

            calls = collect_scope_calls(
                method,
                class_key,
                module_name,
                import_info,
                classes,
                functions,
                self_attributes,
            )

            for target, labels in calls.items():
                relationships[("class", class_key)][target].update(
                    labels
                )

    # Top-level functions.
    for function_key, function_record in functions.items():
        module_name = function_record.module
        import_info = import_maps[module_name]

        calls = collect_scope_calls(
            function_record.node,
            function_key,
            module_name,
            import_info,
            classes,
            functions,
        )

        for target, labels in calls.items():
            relationships[("function", function_key)][target].update(
                labels
            )

    return relationships


# ============================================================
# Mermaid generation
# ============================================================

def generate_diagram(
    classes,
    functions,
    relationships,
    subsystem: str | None = None,
):
    """
    Generates a Mermaid class diagram.

    If subsystem is provided, only nodes belonging to that
    subsystem and relationships between those nodes are included.
    """
    selected_classes = {
        key: record
        for key, record in classes.items()
        if subsystem is None or record.subsystem == subsystem
    }

    selected_functions = {
        key: record
        for key, record in functions.items()
        if subsystem is None or record.subsystem == subsystem
    }

    selected_class_keys = set(selected_classes)
    selected_function_keys = set(selected_functions)

    # Only include functions that participate in relationships.
    used_functions = set()

    for caller, targets in relationships.items():
        caller_kind, caller_key = caller

        if caller_kind == "function":
            if caller_key in selected_function_keys:
                used_functions.add(caller_key)

        for target_kind, target_key in targets:
            if (
                target_kind == "function"
                and target_key in selected_function_keys
            ):
                used_functions.add(target_key)

    lines = [
        "classDiagram",
        "direction LR",
        "",
    ]

    node_ids = {}

    # Classes.
    for key, record in sorted(selected_classes.items()):
        node_id = make_id(record.module, record.name, "C")
        node_ids[("class", key)] = node_id

        label = mermaid_label(record.name)

        lines.append(f'class {node_id}["{label}"]')

        for method in record.methods:
            lines.append(
                f"    {node_id} : +{method}()"
            )

    # Functions.
    for key in sorted(used_functions):
        record = selected_functions[key]

        node_id = make_id(record.module, record.name, "F")
        node_ids[("function", key)] = node_id

        label = mermaid_label(record.name + "()")

        lines.append(
            f'class {node_id}["{label}"] {{'
        )
        lines.append("    <<function>>")
        lines.append("}")

    lines.append("")

    # Relationships.
    for caller, targets in sorted(
        relationships.items(),
        key=lambda item: str(item[0]),
    ):
        caller_kind, caller_key = caller

        caller_id = node_ids.get((caller_kind, caller_key))

        if not caller_id:
            continue

        for target, labels in sorted(
            targets.items(),
            key=lambda item: str(item[0]),
        ):
            target_kind, target_key = target

            target_id = node_ids.get((target_kind, target_key))

            if not target_id:
                continue

            label = ", ".join(sorted(labels))
            label = mermaid_label(label)

            lines.append(
                f"{caller_id} ..> {target_id} : {label}"
            )

    return "\n".join(lines) + "\n", len(node_ids)


# ============================================================
# Public API
# ============================================================

def generate_class_diagrams(
    modules: list[ModuleInfo],
    output_dir: Path,
):
    """
    Generates:
      - all_classes.mmd
      - one diagram per subsystem

    Existing public interface is preserved.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    trees = collect_module_trees(modules)

    classes, functions = collect_records(trees)

    import_maps = collect_imports(
        trees,
        classes,
        functions,
    )

    relationships = collect_relationships(
        trees,
        classes,
        functions,
        import_maps,
    )

    # Overall diagram.
    content, node_count = generate_diagram(
        classes,
        functions,
        relationships,
    )

    all_classes_path = output_dir / "all_classes.mmd"
    all_classes_path.write_text(content, encoding="utf-8")

    relationship_count = sum(
        len(targets)
        for targets in relationships.values()
    )

    print(
        f"[OK] all_classes: {node_count} nodes, "
        f"{relationship_count} relationships -> {all_classes_path}"
    )

    # Subsystem diagrams.
    subsystems = sorted({
        record.subsystem
        for record in classes.values()
    })

    for subsystem in subsystems:
        content, node_count = generate_diagram(
            classes,
            functions,
            relationships,
            subsystem=subsystem,
        )

        path = output_dir / f"{subsystem}.mmd"
        path.write_text(content, encoding="utf-8")

        print(
            f"[OK] {subsystem}: {node_count} nodes -> {path}"
        )



# from __future__ import annotations
#
# import ast
# import re
# from collections import defaultdict
# from pathlib import Path
#
# from .analyzer import ModuleInfo
#
#
# def make_id(module: str, class_name: str) -> str:
#     """Создаёт уникальный технический идентификатор Mermaid."""
#     raw = f"{module}_{class_name}"
#     return "C_" + re.sub(r"\W+", "_", raw)
#
#
# def get_subsystem(module_name: str) -> str:
#     """
#     src.retrieval.dense_retriever -> retrieval
#     src.pipelines.rag_pipeline -> pipelines
#     """
#     parts = module_name.split(".")
#
#     if len(parts) >= 2 and parts[0] == "src":
#         return parts[1]
#
#     return parts[0]
#
#
# def get_project_root() -> Path:
#     """
#     Возвращает корень проекта.
#
#     class_diagram.py находится в:
#     src/utils/repo_analysis/class_diagram.py
#
#     Поэтому поднимаемся на три уровня вверх.
#     """
#     return Path(__file__).resolve().parents[3]
#
#
# def get_module_path(module_name: str) -> Path:
#     """
#     Преобразует имя Python-модуля в путь к исходному файлу.
#
#     Например:
#     src.embeddings.embedder
#     ->
#     PROJECT_ROOT/src/embeddings/embedder.py
#     """
#     project_root = get_project_root()
#
#     relative_path = Path(*module_name.split("."))
#
#     file_path = project_root / relative_path.with_suffix(".py")
#
#     if file_path.exists():
#         return file_path
#
#     package_path = project_root / relative_path / "__init__.py"
#
#     if package_path.exists():
#         return package_path
#
#     return file_path
#
# def get_type_name(node: ast.AST | None) -> str | None:
#     """Извлекает имя класса из аннотации или вызова конструктора."""
#     if node is None:
#         return None
#
#     if isinstance(node, ast.Name):
#         return node.id
#
#     if isinstance(node, ast.Attribute):
#         return node.attr
#
#     if isinstance(node, ast.Subscript):
#         return get_type_name(node.value)
#
#     if isinstance(node, ast.Call):
#         return get_type_name(node.func)
#
#     return None
#
#
# def collect_class_records(
#     modules: dict[str, ModuleInfo],
# ) -> list[dict]:
#     """
#     Собирает классы и их AST-узлы.
#
#     analyzer.py менять не требуется:
#     исходные файлы повторно читаются здесь для анализа использования.
#     """
#     records = []
#
#     for module_name, module in modules.items():
#         if not module.classes:
#             continue
#
#         path = get_module_path(module_name)
#
#         if not path.exists():
#             print(f"[WARNING] Source file not found: {path}")
#             continue
#
#         try:
#             source = path.read_text(encoding="utf-8-sig")
#             tree = ast.parse(source)
#         except (SyntaxError, UnicodeDecodeError) as exc:
#             print(f"[WARNING] Cannot parse {path}: {exc}")
#             continue
#
#         ast_classes = {
#             node.name: node
#             for node in tree.body
#             if isinstance(node, ast.ClassDef)
#         }
#
#         for cls in module.classes:
#             class_node = ast_classes.get(cls.name)
#
#             if class_node is None:
#                 continue
#
#             records.append({
#                 "module": module_name,
#                 "subsystem": get_subsystem(module_name),
#                 "name": cls.name,
#                 "methods": cls.methods,
#                 "node": class_node,
#                 "id": make_id(module_name, cls.name),
#             })
#
#     return records
#
#
# def build_class_index(records: list[dict]) -> dict[str, list[dict]]:
#     """Индекс классов по исходным именам."""
#     index = defaultdict(list)
#
#     for record in records:
#         index[record["name"]].append(record)
#
#     return index
#
#
# def resolve_class(
#     type_name: str | None,
#     current_module: str,
#     class_index: dict[str, list[dict]],
# ) -> dict | None:
#     """
#     Разрешает имя типа в конкретный класс.
#
#     Приоритет:
#     1. Класс из текущего модуля.
#     2. Единственный класс с таким именем во всём проекте.
#
#     Неоднозначные совпадения пропускаются.
#     """
#     if not type_name:
#         return None
#
#     candidates = class_index.get(type_name, [])
#
#     same_module = [
#         item for item in candidates
#         if item["module"] == current_module
#     ]
#
#     if len(same_module) == 1:
#         return same_module[0]
#
#     if len(candidates) == 1:
#         return candidates[0]
#
#     return None
#
#
# def get_constructor_type(node: ast.AST) -> str | None:
#     """Определяет тип объекта при вызове конструктора."""
#     if isinstance(node, ast.Call):
#         return get_type_name(node.func)
#
#     return None
#
#
# def analyze_class_usage(
#     record: dict,
#     class_index: dict[str, list[dict]],
# ) -> dict[tuple[str, str], set[str]]:
#     """
#     Ищет вызовы методов других классов.
#
#     Поддерживает:
#         self.embedder = Embedder()
#         self.embedder.embed(text)
#
#         self.repository: Repository
#         self.repository.save(data)
#
#         retriever = VectorRetriever()
#         retriever.retrieve(query)
#
#         def __init__(self, retriever: VectorRetriever):
#             retriever.retrieve(query)
#     """
#     relationships = defaultdict(set)
#
#     current_class = record
#     current_module = record["module"]
#     class_node = record["node"]
#
#     # Атрибуты self.attribute -> тип класса.
#     self_attributes: dict[str, str] = {}
#
#     # Обрабатываем конструктор и аннотации атрибутов класса.
#     for node in ast.walk(class_node):
#
#         if isinstance(node, ast.AnnAssign):
#             target = node.target
#
#             if (
#                 isinstance(target, ast.Attribute)
#                 and isinstance(target.value, ast.Name)
#                 and target.value.id == "self"
#             ):
#                 type_name = get_type_name(node.annotation)
#
#                 if type_name:
#                     self_attributes[target.attr] = type_name
#
#         elif isinstance(node, ast.Assign):
#             type_name = get_constructor_type(node.value)
#
#             if type_name:
#                 for target in node.targets:
#                     if (
#                         isinstance(target, ast.Attribute)
#                         and isinstance(target.value, ast.Name)
#                         and target.value.id == "self"
#                     ):
#                         self_attributes[target.attr] = type_name
#
#     # Анализируем методы отдельно, чтобы учитывать локальные переменные.
#     for method_node in class_node.body:
#
#         if not isinstance(
#             method_node,
#             (ast.FunctionDef, ast.AsyncFunctionDef),
#         ):
#             continue
#
#         local_variables: dict[str, str] = {}
#
#         # Аннотации аргументов метода.
#         arguments = (
#             method_node.args.posonlyargs
#             + method_node.args.args
#             + method_node.args.kwonlyargs
#         )
#
#         for argument in arguments:
#             type_name = get_type_name(argument.annotation)
#
#             if type_name:
#                 local_variables[argument.arg] = type_name
#
#         if method_node.args.vararg:
#             type_name = get_type_name(method_node.args.vararg.annotation)
#
#             if type_name:
#                 local_variables[method_node.args.vararg.arg] = type_name
#
#         if method_node.args.kwarg:
#             type_name = get_type_name(method_node.args.kwarg.annotation)
#
#             if type_name:
#                 local_variables[method_node.args.kwarg.arg] = type_name
#
#         # Создание локальных объектов и локальные аннотации.
#         for node in ast.walk(method_node):
#
#             if isinstance(node, ast.Assign):
#                 type_name = get_constructor_type(node.value)
#
#                 if type_name:
#                     for target in node.targets:
#                         if isinstance(target, ast.Name):
#                             local_variables[target.id] = type_name
#
#             elif isinstance(node, ast.AnnAssign):
#                 type_name = (
#                     get_type_name(node.annotation)
#                     or get_constructor_type(node.value)
#                 )
#
#                 if type_name and isinstance(node.target, ast.Name):
#                     local_variables[node.target.id] = type_name
#
#         # Ищем вызовы методов.
#         for node in ast.walk(method_node):
#
#             if not isinstance(node, ast.Call):
#                 continue
#
#             if not isinstance(node.func, ast.Attribute):
#                 continue
#
#             method_name = node.func.attr
#             receiver = node.func.value
#
#             target_type = None
#
#             # self.embedder.embed()
#             if (
#                 isinstance(receiver, ast.Attribute)
#                 and isinstance(receiver.value, ast.Name)
#                 and receiver.value.id == "self"
#             ):
#                 target_type = self_attributes.get(receiver.attr)
#
#             # retriever.retrieve()
#             elif isinstance(receiver, ast.Name):
#                 target_type = local_variables.get(receiver.id)
#
#             if not target_type:
#                 continue
#
#             target_class = resolve_class(
#                 target_type,
#                 current_module,
#                 class_index,
#             )
#
#             if target_class is None:
#                 continue
#
#             # Не рисуем вызовы методов самого класса.
#             if target_class["id"] == current_class["id"]:
#                 continue
#
#             relationships[
#                 (current_class["id"], target_class["id"])
#             ].add(method_name)
#
#     return relationships
#
#
# def generate_diagram(
#     records: list[dict],
#     class_index: dict[str, list[dict]],
#     output: Path,
#     title: str,
# ):
#     """Генерирует одну диаграмму для заданного набора классов."""
#
#     lines = [
#         "classDiagram",
#         "direction LR",
#         f"%% {title}",
#     ]
#
#     record_ids = {record["id"] for record in records}
#
#     # Объявления классов.
#     for record in sorted(
#         records,
#         key=lambda item: (item["module"], item["name"]),
#     ):
#         class_id = record["id"]
#         class_name = record["name"]
#
#         # Mermaid label: технический ID не отображается.
#         lines.append(f'class {class_id}["{class_name}"]')
#
#         # Публичные методы.
#         for method in record["methods"]:
#             if not method.startswith("_"):
#                 lines.append(f"    {class_id} : +{method}()")
#
#     # Связи между классами.
#     relationships = defaultdict(set)
#
#     for record in records:
#         found = analyze_class_usage(record, class_index)
#
#         for (source_id, target_id), methods in found.items():
#
#             # В диаграмму попадают только связи между показанными классами.
#             if source_id not in record_ids or target_id not in record_ids:
#                 continue
#
#             relationships[(source_id, target_id)].update(methods)
#
#     for (source_id, target_id), methods in sorted(relationships.items()):
#         methods_label = ", ".join(
#             f"{method}()" for method in sorted(methods)
#         )
#
#         lines.append(
#             f"{source_id} ..> {target_id} : {methods_label}"
#         )
#
#     output.parent.mkdir(parents=True, exist_ok=True)
#     output.write_text("\n".join(lines), encoding="utf-8")
#
#     print(
#         f"[OK] {output.stem}: "
#         f"{len(records)} classes, "
#         f"{len(relationships)} relationships -> {output}"
#     )
#
#
# def generate_class_diagrams(
#     modules: dict[str, ModuleInfo],
#     output_dir: Path,
# ):
#     """
#     Генерирует:
#     1. Общую диаграмму всех классов.
#     2. Отдельные диаграммы по подсистемам.
#     """
#     records = collect_class_records(modules)
#
#     if not records:
#         print("[WARNING] No classes found for diagram generation.")
#         return
#
#     class_index = build_class_index(records)
#
#     # 1. Общая диаграмма проекта.
#     generate_diagram(
#         records=records,
#         class_index=class_index,
#         output=output_dir / "all_classes.mmd",
#         title="All project classes",
#     )
#
#     # 2. Диаграммы отдельных подсистем.
#     groups = defaultdict(list)
#
#     for record in records:
#         groups[record["subsystem"]].append(record)
#
#     for subsystem, subsystem_records in sorted(groups.items()):
#         generate_diagram(
#             records=subsystem_records,
#             class_index=class_index,
#             output=output_dir / f"{subsystem}.mmd",
#             title=f"Subsystem: {subsystem}",
#         )