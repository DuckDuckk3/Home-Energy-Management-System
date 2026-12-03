"""
Data preprocessing and scope-alignment script for HEMS Digital Twin.
Filters out out-of-scope entities (industrial/public buildings, power quality metrics,
multi-home community aggregation, secondary EVs, and public charging stations).
"""

from pathlib import Path
import pandas as pd


def filter_pecan_street(csv_path: str, home_id: int = 1) -> pd.DataFrame:
    """Extract single-home Real Power and Current for Main Panel, Solar, and HVAC."""
    df = pd.read_csv(csv_path)
    in_scope_measures = ["Real Power", "Current"]
    filtered = df[
        (df["Home ID"] == home_id) & (df["Measure"].isin(in_scope_measures))
    ].copy()

    pivoted = filtered.pivot_table(
        index="Datetime (UTC)",
        columns=["Circuit", "Measure"],
        values="Value",
    ).reset_index()
    return pivoted


def filter_opsd_residential(xlsx_path: str, sheet_name: str = "15min") -> pd.DataFrame:
    """Extract only residential1-residential6 columns from OPSD household_data.xlsx."""
    raw = pd.read_excel(xlsx_path, sheet_name=sheet_name, header=None)

    households = raw.iloc[1].ffill()
    feeds = raw.iloc[4]
    data = raw.iloc[6:].copy()

    selected_cols = [0]  # Timestamp column
    col_names = ["utc_timestamp"]

    for idx in range(2, raw.shape[1] - 1):
        hh = str(households.iloc[idx])
        feed = str(feeds.iloc[idx])
        if hh.startswith("residential"):
            selected_cols.append(idx)
            col_names.append(f"{hh}_{feed}")

    df_res = data.iloc[:, selected_cols].copy()
    df_res.columns = col_names
    df_res["utc_timestamp"] = pd.to_datetime(df_res["utc_timestamp"])
    return df_res


def extract_single_prosumer_scenario(xlsx_path: str, player_id: int = 1) -> pd.DataFrame:
    """Extract a single household (Load, PV, EV1, tariffs) from the 250-player EC dataset."""
    xls = pd.ExcelFile(xlsx_path)

    load_df = pd.read_excel(xls, "Load")[["Unnamed: 0", player_id]].rename(
        columns={"Unnamed: 0": "period", player_id: "load_kw"}
    )
    pv_df = pd.read_excel(xls, "PV")[[player_id]].rename(columns={player_id: "pv_kw"})
    ev1_df = pd.read_excel(xls, "EV1 Load")[[player_id]].rename(
        columns={player_id: "ev1_load_kw"}
    )
    ev1_home = pd.read_excel(xls, "EV1 at Home (x)")[[player_id]].rename(
        columns={player_id: "ev1_at_home"}
    )
    buy_price = pd.read_excel(xls, "Buy Price")[[player_id]].rename(
        columns={player_id: "buy_price_eur_kwh"}
    )
    sell_price = pd.read_excel(xls, "Sell Price")[[player_id]].rename(
        columns={player_id: "sell_price_eur_kwh"}
    )

    scenario = pd.concat(
        [load_df, pv_df, ev1_df, ev1_home, buy_price, sell_price], axis=1
    )
    return scenario


if __name__ == "__main__":
    out_dir = Path("data/processed")
    out_dir.mkdir(parents=True, exist_ok=True)

    ps_clean = filter_pecan_street("PecanStreet_10_Homes_1Min_Data.csv", home_id=1)
    ps_clean.to_csv(out_dir / "pecan_home1_1min.csv", index=False)

    opsd_clean = filter_opsd_residential("household_data.xlsx", sheet_name="15min")
    opsd_clean.to_csv(out_dir / "opsd_residential_15min.csv", index=False)

    ec_clean = extract_single_prosumer_scenario("EC_EV_dataset (fixed error).xlsx", player_id=1)
    ec_clean.to_csv(out_dir / "single_prosumer_24h_scenario.csv", index=False)

    print("Successfully exported in-scope datasets to data/processed/")
