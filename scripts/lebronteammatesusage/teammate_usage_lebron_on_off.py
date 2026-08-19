import time
from pathlib import Path

import pandas as pd

from nba_api.stats.endpoints import commonteamroster
from nba_api.stats.endpoints import playervsplayer
from nba_api.stats.static import teams


LEBRON_ID = 2544
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
OUTPUT_PATH = DATA_DIR / "teammate_usage_lebron_on_off.csv"

TRANSITIONS = [
    {
        "TEAM": "MIA",
        "ARRIVAL_SEASON": "2010-11",
    },
    {
        "TEAM": "CLE",
        "ARRIVAL_SEASON": "2014-15",
    },
    {
        "TEAM": "LAL",
        "ARRIVAL_SEASON": "2018-19",
    },
]


def get_team_id(team_abbreviation):
    team = teams.find_team_by_abbreviation(team_abbreviation)

    if team is None:
        raise ValueError(f"Team not found: {team_abbreviation}")

    return team["id"]


def get_teammates(team_id, season):
    roster = commonteamroster.CommonTeamRoster(
        team_id=team_id,
        season=season,
        timeout=60,
    ).common_team_roster.get_data_frame()

    return roster.loc[
        roster["PLAYER_ID"] != LEBRON_ID,
        ["PLAYER_ID", "PLAYER"],
    ].copy()


def get_on_off_usage(player_id, season):
    response = playervsplayer.PlayerVsPlayer(
        player_id=player_id,
        vs_player_id=LEBRON_ID,
        season=season,
        season_type_playoffs="Regular Season",
        measure_type_detailed_defense="Advanced",
        per_mode_detailed="PerGame",
        timeout=60,
    )

    df = response.on_off_court.get_data_frame()

    if "USG_PCT" not in df.columns:
        raise ValueError(
            f"USG_PCT not returned for player {player_id}. "
            f"Columns: {df.columns.tolist()}"
        )

    return df


def find_status_row(df, status):
    mask = (
        df["COURT_STATUS"]
        .astype(str)
        .str.contains(status, case=False, na=False)
    )

    row = df[mask]

    if row.empty:
        return None

    return row.iloc[0]


def load_completed_rows():
    if not OUTPUT_PATH.exists() or OUTPUT_PATH.stat().st_size == 0:
        return set()

    existing = pd.read_csv(OUTPUT_PATH)
    key_columns = {"PLAYER_ID", "LEBRON_TEAM", "ARRIVAL_SEASON"}

    if not key_columns.issubset(existing.columns):
        raise ValueError(
            f"{OUTPUT_PATH} is missing required columns: "
            f"{sorted(key_columns - set(existing.columns))}"
        )

    return {
        (int(row.PLAYER_ID), str(row.LEBRON_TEAM), str(row.ARRIVAL_SEASON))
        for row in existing.itertuples(index=False)
    }


def append_result(result):
    write_header = not OUTPUT_PATH.exists() or OUTPUT_PATH.stat().st_size == 0

    try:
        pd.DataFrame([result]).to_csv(
            OUTPUT_PATH,
            mode="a",
            header=write_header,
            index=False,
        )
    except PermissionError as error:
        raise PermissionError(
            f"Cannot write to {OUTPUT_PATH}. Close it in Excel, Power BI, "
            "or any other program using it, then rerun the script."
        ) from error


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    completed_rows = load_completed_rows()

    for transition in TRANSITIONS:
        team_abbr = transition["TEAM"]
        arrival_season = transition["ARRIVAL_SEASON"]

        team_id = get_team_id(team_abbr)
        teammates = get_teammates(team_id, arrival_season)

        print(f"\n{team_abbr} - {arrival_season}")

        for _, teammate in teammates.iterrows():
            player_id = teammate["PLAYER_ID"]
            player_name = teammate["PLAYER"]
            row_key = (int(player_id), team_abbr, arrival_season)

            if row_key in completed_rows:
                print(f"Skipping {player_name}; already in CSV.")
                continue

            print(f"Getting {player_name}...")

            try:
                df = get_on_off_usage(
                    player_id=player_id,
                    season=arrival_season,
                )

                on_row = find_status_row(df, "On")
                off_row = find_status_row(df, "Off")

                on_usg = (
                    on_row["USG_PCT"]
                    if on_row is not None
                    else pd.NA
                )

                off_usg = (
                    off_row["USG_PCT"]
                    if off_row is not None
                    else pd.NA
                )

                on_minutes = (
                    on_row["MIN"]
                    if on_row is not None
                    else pd.NA
                )

                off_minutes = (
                    off_row["MIN"]
                    if off_row is not None
                    else pd.NA
                )

                if pd.notna(on_usg) and pd.notna(off_usg):
                    difference = off_usg - on_usg
                else:
                    difference = pd.NA

                result = {
                    "PLAYER_ID": player_id,
                    "PLAYER_NAME": player_name,
                    "LEBRON_TEAM": team_abbr,
                    "ARRIVAL_SEASON": arrival_season,
                    "LEBRON_ON_MIN": on_minutes,
                    "LEBRON_ON_USG_PCT": on_usg,
                    "LEBRON_OFF_MIN": off_minutes,
                    "LEBRON_OFF_USG_PCT": off_usg,
                    "OFF_MINUS_ON_USG_PCT": difference,
                }

                append_result(result)
                results.append(result)
                completed_rows.add(row_key)

            except Exception as e:
                print(f"Failed for {player_name}: {e}")

            time.sleep(0.6)

    print("\nFinished.")
    print(f"Added {len(results)} new rows to {OUTPUT_PATH}.")


if __name__ == "__main__":
    main()
