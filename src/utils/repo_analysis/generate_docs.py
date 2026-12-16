from pathlib import Path

from utils.repo_analysis.analyzer import PythonAnalyzer
from utils.repo_analysis.class_diagram import (
    generate_class_diagrams,
)
from utils.repo_analysis.dependency_diagram import (
    generate_dependency_diagram,
)
from utils.repo_analysis.pipeline_diagram import (
    generate_pipeline_diagrams,
)
from utils.repo_analysis.renderer import render_mermaid


BASE_DIR = Path(__file__).resolve().parents[3]

SOURCE_DIR = BASE_DIR / "src"
OUTPUT_DIR = BASE_DIR / "docs" / "architecture"

CONFIG_PATH = (
    BASE_DIR
    / "docs"
    / "architecture"
    / "pipelines.json"
)


def main():
    print("Analyzing Python project...")

    analyzer = PythonAnalyzer(SOURCE_DIR)
    modules = analyzer.analyze()

    print("\n========== CLASS ANALYSIS ==========")

    total_classes = 0

    for module_name, module in sorted(modules.items()):
        count = len(module.classes)
        total_classes += count

        if count > 0:
            print(f"\n{module_name}: {count} classes")

            for cls in module.classes:
                print(f"    - {cls.name}")

    print("\n========== SUMMARY ==========")
    print(f"Total modules: {len(modules)}")
    print(f"Total classes: {total_classes}")

    print(f"Found modules: {len(modules)}")

    # 1. Class Diagram
    generate_class_diagrams(
        modules,
        OUTPUT_DIR / "classes"
    )

    # 2. Dependency Graph
    generate_dependency_diagram(
        modules,
        OUTPUT_DIR / "dependencies.mmd",
    )

    # 3. Pipeline Diagrams
    generate_pipeline_diagrams(
        CONFIG_PATH,
        OUTPUT_DIR / "pipelines",
    )

    # 4. Render all Mermaid files
    render_mermaid(OUTPUT_DIR)

    print("\nDocumentation generated successfully!")


if __name__ == "__main__":
    main()