import os
import shutil
import subprocess
from pathlib import Path


def find_mermaid_cli() -> str:
    if os.name == "nt":
        npm_mmdc = Path(os.environ["APPDATA"]) / "npm" / "mmdc.cmd"

        if npm_mmdc.exists():
            return str(npm_mmdc)

    executable = shutil.which("mmdc")

    if executable:
        return executable

    raise FileNotFoundError(
        "Mermaid CLI not found. "
        "Install it using: npm install -g @mermaid-js/mermaid-cli"
    )


def render_mermaid(source_dir: Path):
    mmdc = find_mermaid_cli()

    for source in source_dir.rglob("*.mmd"):
        output = source.with_suffix(".svg")

        command = [
            "cmd.exe", "/c",
            mmdc,
            "-i", str(source),
            "-o", str(output),
        ]

        print(f"[RENDER] {source.name}")

        subprocess.run(command, check=True)

        print(f"[OK] {output}")