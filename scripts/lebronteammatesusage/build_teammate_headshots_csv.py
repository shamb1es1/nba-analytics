"""Download full NBA CDN headshots for players in the teammate CSV files."""

from __future__ import annotations

import argparse
import base64
import csv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import requests
import urllib3
from PIL import Image


PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
DEFAULT_INPUTS = (
    DATA_DIR / "teammate_usage_before_after.csv",
    DATA_DIR / "teammate_usage_lebron_on_off.csv",
)
DEFAULT_OUTPUT = DATA_DIR / "teammate_headshots_base64.csv"
DEFAULT_POWER_BI_OUTPUT = DATA_DIR / "teammate_headshots_powerbi.csv"
HEADSHOT_URL = "https://cdn.nba.com/headshots/nba/latest/1040x760/{player_id}.png"
POWER_BI_TEXT_LIMIT = 32_766
POWER_BI_THUMBNAIL_SIZES = ((96, 70), (80, 58), (64, 47), (55, 40))


@dataclass(frozen=True)
class Player:
    player_id: int
    player_name: str


def make_power_bi_data_uri(image_bytes: bytes) -> str:
    """Return a resized PNG data URI that fits Power BI's text-value limit."""

    with Image.open(BytesIO(image_bytes)) as source_image:
        image = source_image.convert("RGBA")

    for size in POWER_BI_THUMBNAIL_SIZES:
        thumbnail = image.copy()
        thumbnail.thumbnail(size, Image.Resampling.LANCZOS)
        output = BytesIO()
        thumbnail.save(output, format="PNG", optimize=True)
        encoded = base64.b64encode(output.getvalue()).decode("ascii")
        data_uri = f"data:image/png;base64,{encoded}"
        if len(data_uri) <= POWER_BI_TEXT_LIMIT:
            return data_uri

    raise ValueError("Unable to create a thumbnail within Power BI's text limit")


def read_players(input_paths: list[Path]) -> list[Player]:
    """Read and deduplicate players by NBA player ID."""

    players: dict[int, Player] = {}
    for input_path in input_paths:
        with input_path.open(newline="", encoding="utf-8-sig") as input_file:
            reader = csv.DictReader(input_file)
            required = {"PLAYER_ID", "PLAYER_NAME"}
            missing = required.difference(reader.fieldnames or ())
            if missing:
                raise ValueError(
                    f"{input_path} is missing columns: {', '.join(sorted(missing))}"
                )

            for row in reader:
                player_id = int(row["PLAYER_ID"])
                players.setdefault(
                    player_id,
                    Player(player_id=player_id, player_name=row["PLAYER_NAME"].strip()),
                )

    return sorted(players.values(), key=lambda player: player.player_name.casefold())


def download_headshot(
    player: Player,
    timeout: float,
    verify_tls: bool,
) -> dict[str, str | int]:
    """Download one full-resolution headshot and encode it as a data URI."""

    url = HEADSHOT_URL.format(player_id=player.player_id)
    try:
        response = requests.get(
            url,
            headers={"User-Agent": "nba-analytics-headshot-export/1.0"},
            timeout=timeout,
            verify=verify_tls,
        )
        response.raise_for_status()

        mime_type = response.headers.get("Content-Type", "image/png").split(";", 1)[0]
        if not mime_type.startswith("image/"):
            raise ValueError(f"CDN returned {mime_type}, not an image")

        encoded = base64.b64encode(response.content).decode("ascii")
        data_uri = f"data:{mime_type};base64,{encoded}"
        power_bi_data_uri = make_power_bi_data_uri(response.content)
        return {
            "PLAYER_ID": player.player_id,
            "PLAYER_NAME": player.player_name,
            "HEADSHOT_URL": url,
            "MIME_TYPE": mime_type,
            "IMAGE_BYTES": len(response.content),
            "HEADSHOT_DATA_URI": data_uri,
            "POWER_BI_HEADSHOT_DATA_URI": power_bi_data_uri,
            "DOWNLOAD_ERROR": "",
        }
    except (requests.RequestException, ValueError) as error:
        return {
            "PLAYER_ID": player.player_id,
            "PLAYER_NAME": player.player_name,
            "HEADSHOT_URL": url,
            "MIME_TYPE": "",
            "IMAGE_BYTES": 0,
            "HEADSHOT_DATA_URI": "",
            "POWER_BI_HEADSHOT_DATA_URI": "",
            "DOWNLOAD_ERROR": str(error),
        }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create a CSV of unique players and their full-resolution NBA CDN "
            "headshots encoded as base64 data URIs."
        )
    )
    parser.add_argument(
        "--inputs",
        nargs="+",
        type=Path,
        default=list(DEFAULT_INPUTS),
        help="Input CSV files containing PLAYER_ID and PLAYER_NAME columns.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output CSV path. Default: {DEFAULT_OUTPUT.name}",
    )
    parser.add_argument(
        "--power-bi-output",
        type=Path,
        default=DEFAULT_POWER_BI_OUTPUT,
        help=(
            "Output path for resized data URIs that fit Power BI's text limit. "
            f"Default: {DEFAULT_POWER_BI_OUTPUT.name}"
        ),
    )
    parser.add_argument("--max-workers", type=int, default=8)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument(
        "--insecure",
        action="store_true",
        help=(
            "Disable TLS certificate verification. Use only when a trusted local "
            "proxy prevents normal NBA CDN certificate validation."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    players = read_players([path.resolve() for path in args.inputs])
    verify_tls = not args.insecure
    if not verify_tls:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    with ThreadPoolExecutor(max_workers=max(1, args.max_workers)) as executor:
        rows = list(
            executor.map(
                lambda player: download_headshot(player, args.timeout, verify_tls),
                players,
            )
        )

    output_path = args.output.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "PLAYER_ID",
        "PLAYER_NAME",
        "HEADSHOT_URL",
        "MIME_TYPE",
        "IMAGE_BYTES",
        "HEADSHOT_DATA_URI",
        "DOWNLOAD_ERROR",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(
            output_file,
            fieldnames=fieldnames,
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)

    power_bi_output_path = args.power_bi_output.resolve()
    power_bi_output_path.parent.mkdir(parents=True, exist_ok=True)
    power_bi_fieldnames = [
        "PLAYER_ID",
        "PLAYER_NAME",
        "HEADSHOT_URL",
        "HEADSHOT_DATA_URI",
        "DOWNLOAD_ERROR",
    ]
    with power_bi_output_path.open(
        "w", newline="", encoding="utf-8"
    ) as output_file:
        writer = csv.DictWriter(output_file, fieldnames=power_bi_fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "PLAYER_ID": row["PLAYER_ID"],
                    "PLAYER_NAME": row["PLAYER_NAME"],
                    "HEADSHOT_URL": row["HEADSHOT_URL"],
                    "HEADSHOT_DATA_URI": row["POWER_BI_HEADSHOT_DATA_URI"],
                    "DOWNLOAD_ERROR": row["DOWNLOAD_ERROR"],
                }
            )

    failures = sum(bool(row["DOWNLOAD_ERROR"]) for row in rows)
    print(f"Wrote {len(rows)} unique players to {output_path}")
    print(f"Wrote Power BI thumbnails to {power_bi_output_path}")
    print(f"Successful downloads: {len(rows) - failures}; failures: {failures}")


if __name__ == "__main__":
    main()
