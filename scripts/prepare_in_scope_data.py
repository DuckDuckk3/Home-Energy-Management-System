"""
Scope-aligned multi-household data preparation pipeline for HEMS Digital Twin.
Extracts single-household panel records from Pecan Street (Homes 1-10),
OPSD (residential1-residential6), and Energy Community datasets while
filtering out out-of-scope entities (industrial/public buildings, power quality
metrics, community P2P aggregation, secondary EVs, and public charging stations).
"""

from pathlib import Path
import numpy as np
import pandas as pd


RAW_DIR = Path(r"C:\Users\Lenovo\OneDrive - Hanoi University of Science and Technology\Desktop\ĐA1\data\origin")
OUT_DIR = Path(r"C:\Users\Lenovo\OneDrive - Hanoi University of Science and Technology\Desktop\ĐA1\data\processed")


def prepare_pecan_street_all_homes() -> pd.DataFrame:
    """Extract 1-min Real Power and Current across Homes 1-10 for in-scope circuits."""
    csv_path = RAW_DIR / "PecanStreet_10_Homes_1Min_Data.csv"
    df = pd.read_csv(csv_path, low_memory=False)

    in_scope_circuits = ["Main Panel", "Solar", "HVAC Condenser", "HVAC Fan"]
    in_scope_measures = ["Real Power", "Current"]

    filtered = df[
        (df["Circuit"].isin(in_scope_circuits))
        & (df["Measure"].isin(in_scope_measures))
    ].copy()

    pivoted = filtered.pivot_table(
        index=["Home ID", "Datetime (UTC)"],
        columns=["Circuit", "Measure"],
        values="Value",
    )
    pivoted.columns = [
        f"{c.lower().replace(' ', '_')}_{m.lower().replace(' ', '_')}"
        for c, m in pivoted.columns
    ]
    pivoted = pivoted.reset_index().rename(
        columns={"Home ID": "home_id", "Datetime (UTC)": "utc_timestamp"}
    )
    pivoted["utc_timestamp"] = pd.to_datetime(pivoted["utc_timestamp"], utc=True)
    pivoted = pivoted.sort_values(["home_id", "utc_timestamp"]).reset_index(drop=True)

    # Nominal grid voltage parameter (explicitly documented simulator assumption)
    pivoted["nominal_voltage_v"] = 240.0
    return pivoted


def prepare_opsd_all_residential(sheet_name: str = "15min") -> pd.DataFrame:
    """
    Extract residential1-residential6 cumulative energy feeds (kWh) from OPSD
    household_data.xlsx and convert contiguous intervals into interval average power (kW).
    Excludes industrial1-3, public1-2, and non-contiguous meter gaps.
    """
    xlsx_path = RAW_DIR / "household_data.xlsx"
    raw = pd.read_excel(xlsx_path, sheet_name=sheet_name, header=None)

    households = raw.iloc[1].ffill()
    feeds = raw.iloc[4]
    data = raw.iloc[6:].copy()
    timestamps = pd.to_datetime(data.iloc[:, 0], utc=True)

    dt_hours = 0.25 if sheet_name == "15min" else 1.0
    dt_seconds = int(dt_hours * 3600)

    all_homes_frames = []
    target_homes = [f"residential{i}" for i in range(1, 7)]

    for hh_idx, hh_name in enumerate(target_homes, start=1):
        hh_cols = {}
        for col_idx in range(2, raw.shape[1] - 1):
            if str(households.iloc[col_idx]) == hh_name:
                feed_name = str(feeds.iloc[col_idx])
                hh_cols[feed_name] = pd.to_numeric(data.iloc[:, col_idx], errors="coerce")

        if "grid_import" not in hh_cols:
            continue

        df_hh = pd.DataFrame({"utc_timestamp": timestamps})
        for feed_name, series in hh_cols.items():
            df_hh[feed_name] = series.values

        df_hh = df_hh.dropna(subset=["grid_import"]).sort_values("utc_timestamp").reset_index(drop=True)
        step_sec = df_hh["utc_timestamp"].diff().dt.total_seconds()

        e_import = df_hh["grid_import"].diff()
        e_export = df_hh["grid_export"].diff() if "grid_export" in df_hh.columns else pd.Series(0.0, index=df_hh.index)
        e_pv = df_hh["pv"].diff() if "pv" in df_hh.columns else pd.Series(0.0, index=df_hh.index)

        valid_mask = (
            step_sec.eq(dt_seconds)
            & e_import.ge(0)
            & e_export.fillna(0.0).ge(0)
            & e_pv.fillna(0.0).ge(0)
        )

        clean = pd.DataFrame({
            "household_id": hh_idx,
            "household_key": hh_name,
            "utc_timestamp": df_hh.loc[valid_mask, "utc_timestamp"],
            "p_grid_import_kw": e_import.loc[valid_mask] / dt_hours,
            "p_grid_export_kw": e_export.fillna(0.0).loc[valid_mask] / dt_hours,
            "p_pv_kw": e_pv.fillna(0.0).loc[valid_mask] / dt_hours,
        })

        # Instantaneous household load balance: P_load = P_import + P_pv - P_export
        clean["p_load_kw"] = (
            clean["p_grid_import_kw"] + clean["p_pv_kw"] - clean["p_grid_export_kw"]
        ).clip(lower=0.0)

        for app_col in ["heat_pump", "ev", "dishwasher", "washing_machine", "refrigerator", "freezer", "circulation_pump"]:
            if app_col in df_hh.columns:
                e_app = df_hh[app_col].diff()
                p_app = np.where(step_sec.eq(dt_seconds) & e_app.ge(0), e_app / dt_hours, np.nan)
                clean[f"p_{app_col}_kw"] = p_app[valid_mask]
            else:
                clean[f"p_{app_col}_kw"] = np.nan

        all_homes_frames.append(clean)

    panel_df = pd.concat(all_homes_frames, axis=0, ignore_index=True)
    panel_df = panel_df.sort_values(["household_id", "utc_timestamp"]).reset_index(drop=True)
    return panel_df


def prepare_ec_single_prosumer(player_id: int = 1) -> pd.DataFrame:
    """Extract 24-hour (96 x 15-min) prosumer profile and tariffs from EC_EV_dataset."""
    xlsx_path = RAW_DIR / "EC_EV_dataset (fixed error).xlsx"
    xls = pd.ExcelFile(xlsx_path)

    load_df = pd.read_excel(xls, "Load")[["Unnamed: 0", player_id]].rename(
        columns={"Unnamed: 0": "period", player_id: "p_load_kw"}
    )
    pv_df = pd.read_excel(xls, "PV")[[player_id]].rename(columns={player_id: "p_pv_kw"})
    ev1_load = pd.read_excel(xls, "EV1 Load")[[player_id]].rename(columns={player_id: "p_ev1_load_kw"})
    ev1_home = pd.read_excel(xls, "EV1 at Home (x)")[[player_id]].rename(columns={player_id: "ev1_at_home"})
    ev1_max_dis = pd.read_excel(xls, "Max EV1 Dis-Charge")[[player_id]].rename(
        columns={player_id: "max_ev1_discharge_kw"}
    )
    buy_price = pd.read_excel(xls, "Buy Price")[[player_id]].rename(columns={player_id: "buy_price_eur_kwh"})
    sell_price = pd.read_excel(xls, "Sell Price")[[player_id]].rename(columns={player_id: "sell_price_eur_kwh"})

    scenario = pd.concat(
        [load_df, pv_df, ev1_load, ev1_home, ev1_max_dis, buy_price, sell_price],
        axis=1,
    )
    scenario.insert(0, "prosumer_id", player_id)
    return scenario


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    ps_df = prepare_pecan_street_all_homes()
    ps_df.to_csv(OUT_DIR / "pecan_10_homes_1min.csv", index=False)
    print(f"[OK] Saved pecan_10_homes_1min.csv ({len(ps_df):,} rows across {ps_df['home_id'].nunique()} homes)")

    opsd_df = prepare_opsd_all_residential(sheet_name="15min")
    opsd_df.to_csv(OUT_DIR / "opsd_all_residential_15min.csv", index=False)
    print(f"[OK] Saved opsd_all_residential_15min.csv ({len(opsd_df):,} rows across {opsd_df['household_id'].nunique()} homes)")

    ec_df = prepare_ec_single_prosumer(player_id=1)
    ec_df.to_csv(OUT_DIR / "ec_prosumer1_24h.csv", index=False)
    print(f"[OK] Saved ec_prosumer1_24h.csv ({len(ec_df):,} rows)")
