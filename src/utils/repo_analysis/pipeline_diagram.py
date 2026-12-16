import json
from pathlib import Path


def generate_pipeline_diagrams(
    config_path: Path,
    output_dir: Path,
):
    config = json.loads(
        config_path.read_text(encoding="utf-8")
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    for key, pipeline in config.items():
        lines = [
            "flowchart TD",
            f'    %% {pipeline["title"]}'
        ]

        for node_id, label in pipeline["nodes"]:
            lines.append(
                f'    {node_id}["{label}"]'
            )

        for source, target in pipeline["edges"]:
            lines.append(
                f"    {source} --> {target}"
            )

        output = output_dir / f"{key}.mmd"

        output.write_text(
            "\n".join(lines),
            encoding="utf-8"
        )