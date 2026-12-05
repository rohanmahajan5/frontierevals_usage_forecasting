"""Write datasets/<dataset>/dataset.toml from builder/templates/dataset.toml and the task folders present.

Usage: uv run --with valkyrie-sdk python builder/make_dataset_toml.py datasets/shape_twins [--version 0.1.0]

Task digests come from valkyrie.sdk.task_content.task_digest (the same digest `valk dataset push` checks).
Each task folder must have a task.toml whose [task].name is set (see builder/templates/task.toml).
"""

import argparse
import tomllib
from pathlib import Path

from valkyrie.sdk.task_content import task_digest

TEMPLATE = Path(__file__).parent / "templates" / "dataset.toml"
DESCRIPTIONS = {
    "shape_twins": "Quote-and-Deliver shape twins: same units, wide/chain/diamond dependency DAGs.",
    "hollowed": "Quote-and-Deliver hollowed repository: reimplement removed modules against hidden tests.",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset_dir", type=Path)
    parser.add_argument("--version", default="0.1.0")
    args = parser.parse_args()
    root: Path = args.dataset_dir
    dataset = root.name

    tasks = []
    for folder in sorted(p for p in root.iterdir() if (p / "task.toml").is_file()):
        name = tomllib.loads((folder / "task.toml").read_text())["task"]["name"]
        tasks.append((name, task_digest(folder)))
    if not tasks:
        raise SystemExit(f"no task folders with task.toml under {root}")

    text = (
        TEMPLATE.read_text()
        .replace("{{DATASET}}", dataset.replace("_", "-"))
        .replace("{{VERSION}}", args.version)
        .replace("{{DESCRIPTION}}", DESCRIPTIONS.get(dataset, f"Quote-and-Deliver {dataset}"))
    )
    text = text.split("# One entry per task folder", 1)[0].rstrip() + "\n"
    for name, digest in tasks:
        text += f'\n[[tasks]]\nname = "{name}"\ndigest = "{digest}"\n'
    (root / "dataset.toml").write_text(text)
    print(f"wrote {root / 'dataset.toml'} with {len(tasks)} tasks")


if __name__ == "__main__":
    main()
