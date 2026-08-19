"""Sync readable Vega-Lite specs into the Power BI Deneb visual definitions."""

from __future__ import annotations

import json
from pathlib import Path


REPORT_DIR = Path(__file__).resolve().parent.parent
SPEC_DIR = Path(__file__).resolve().parent

SPEC_TO_VISUAL = {
    "before_after_headshots.json": (
        "definition/pages/af3ff592231753bc4875/visuals/"
        "a1000000000000000001/visual.json"
    ),
    "on_off_headshots.json": (
        "definition/pages/b74177e20d2e43d19a61/visuals/"
        "b1000000000000000001/visual.json"
    ),
    "before_after_markers.json": (
        "definition/pages/c2920dbe1fd9480c98b2/visuals/"
        "c1000000000000000001/visual.json"
    ),
    "on_off_markers.json": (
        "definition/pages/d17b7f3344934bd1a0a1/visuals/"
        "d1000000000000000001/visual.json"
    ),
}


def main() -> None:
    for spec_name, visual_relative_path in SPEC_TO_VISUAL.items():
        spec_path = SPEC_DIR / spec_name
        visual_path = REPORT_DIR / visual_relative_path

        spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
        formatted_spec = json.dumps(spec, indent=2, ensure_ascii=False)

        visual = json.loads(visual_path.read_text(encoding="utf-8-sig"))
        literal = visual["visual"]["objects"]["vega"][0]["properties"][
            "jsonSpec"
        ]["expr"]["Literal"]

        # Power BI stores the Deneb spec as a single-quoted expression.
        literal["Value"] = "'" + formatted_spec.replace("'", "''") + "'"

        visual_path.write_text(
            json.dumps(visual, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Synced {spec_name} -> {visual_relative_path}")


if __name__ == "__main__":
    main()
