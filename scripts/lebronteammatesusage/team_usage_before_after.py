import time
from pathlib import Path

import pandas as pd

from nba_api.stats.endpoints import commonteamroster
from nba_api.stats.endpoints import playerdashboardbyyearoveryear
from nba_api.stats.static import teams


LEBRON_ID = 2544
PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
OUTPUT_PATH = DATA_DIR / "teammate_usage_before_after.csv"

TRANSITIONS = [
    {
        "TEAM": "MIA",
        "PREVIOUS_SEASON": "2009-10",
        "ARRIVAL_SEASON": "2010-11",
    },
    {
        "TEAM": "CLE",
        "PREVIOUS_SEASON": "2013-14",
        "ARRIVAL_SEASON": "2014-15",
    },
    {
        "TEAM": "LAL",
        "PREVIOUS_SEASON": "2017-18",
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


def get_usage_by_year(player_id, arrival_season):
    response = playerdashboardbyyearoveryear.PlayerDashboardByYearOverYear(
        player_id=player_id,
        season=arrival_season,
        season_type_playoffs="Regular Season",
        measure_type_detailed="Advanced",
        per_mode_detailed="PerGame",
        timeout=60,
    )

    df = response.by_year_player_dashboard.get_data_frame()

    if "USG_PCT" not in df.columns:
        raise ValueError(
            f"USG_PCT not returned for player {player_id}. "
            f"Columns: {df.columns.tolist()}"
        )

    return df


def get_season_value(df, season, column):
    row = df[df["GROUP_VALUE"] == season]

    if row.empty:
        return pd.NA

    return row.iloc[0][column]


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    results = []

    for transition in TRANSITIONS:
        team_abbr = transition["TEAM"]
        previous_season = transition["PREVIOUS_SEASON"]
        arrival_season = transition["ARRIVAL_SEASON"]

        team_id = get_team_id(team_abbr)
        teammates = get_teammates(team_id, arrival_season)

        print(f"\n{team_abbr} - {arrival_season}")

        for _, teammate in teammates.iterrows():
            player_id = teammate["PLAYER_ID"]
            player_name = teammate["PLAYER"]

            print(f"Getting {player_name}...")

            try:
                df = get_usage_by_year(
                    player_id=player_id,
                    arrival_season=arrival_season,
                )

                previous_usg = get_season_value(
                    df,
                    previous_season,
                    "USG_PCT",
                )

                arrival_usg = get_season_value(
                    df,
                    arrival_season,
                    "USG_PCT",
                )

                previous_team = get_season_value(
                    df,
                    previous_season,
                    "TEAM_ABBREVIATION",
                )

                arrival_team = get_season_value(
                    df,
                    arrival_season,
                    "TEAM_ABBREVIATION",
                )

                if pd.notna(previous_usg) and pd.notna(arrival_usg):
                    change = arrival_usg - previous_usg
                else:
                    change = pd.NA

                results.append(
                    {
                        "PLAYER_ID": player_id,
                        "PLAYER_NAME": player_name,
                        "LEBRON_TEAM": team_abbr,
                        "PREVIOUS_SEASON": previous_season,
                        "PREVIOUS_TEAM": previous_team,
                        "PREVIOUS_USG_PCT": previous_usg,
                        "ARRIVAL_SEASON": arrival_season,
                        "ARRIVAL_TEAM": arrival_team,
                        "ARRIVAL_USG_PCT": arrival_usg,
                        "USG_PCT_CHANGE": change,
                    }
                )

            except Exception as e:
                print(f"Failed for {player_name}: {e}")

            time.sleep(0.6)

    results_df = pd.DataFrame(results)

    results_df.to_csv(
        OUTPUT_PATH,
        index=False,
    )

    print("\nFinished.")
    print(results_df)


if __name__ == "__main__":
    main()
