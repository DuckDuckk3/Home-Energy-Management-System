# HEMS Digital Twin: IoT-Enabled Home Energy Management System

A software-simulated **Home Energy Management System (HEMS)** integrating **IoT messaging (MQTT)**, **Machine Learning load forecasting (Random Forest)**, **Digital Twin state synchronization**, and a **PySide6 desktop interface**.

Developed as Project I at the School of Electrical and Electronic Engineering, Hanoi University of Science and Technology (HUST).

---

## 1. System Scope & Energy Components

This project models a **single residential household** operating in a software simulation environment (with a target low-voltage DC hardware prototype design based on **ESP32-WROOM-32**, **INA219** current/power sensors, and **relays**).

### Modeled Energy Components
- **Utility Grid (`P_grid_buy`, `P_grid_sell`):** Bi-directional power exchange constrained by contracted import/export limits and time-of-use tariffs.
- **Solar Photovoltaic (`P_pv`):** Local renewable generation (the sole renewable source within project scope).
- **Battery Energy Storage System (`BESS`):** Bi-directional storage governed by capacity, max charge/discharge rates, round-trip efficiency, and State-of-Charge bounds (`SoC_min <= SoC <= SoC_max`).
- **Electric Vehicle (`EV`):** Time-flexible residential charging load (and optional V2H discharge) constrained by home connection schedules.
- **Household Loads (`P_load`):**
  - *Non-controllable loads:* Refrigerator, freezer, baseline lighting.
  - *Controllable / shiftable loads:* Washing machine, dishwasher, heat pump / HVAC, circulation pump, and relay-switched DC test loads.

---

## 2. Core Functional Modules

1. **Telemetry Ingestion (MQTT):** Publishes and receives JSON payloads (`voltage`, `current`, `power`, `device_state`) via Mosquitto MQTT Broker.
2. **Data Validation & Persistence (MySQL):** Validates JSON schemas, rejects out-of-range physical values, standardizes sampling intervals (`kWh` to `kW`), and stores time-series records in MySQL.
3. **Energy Monitoring (PySide6 GUI):** Visualizes real-time power flows, historical consumption, BESS `SoC`, and solar self-consumption metrics.
4. **Digital Twin Synchronization:** Tracks `Telemetry State`, `Desired State`, and `Reported State` per device; flags stale telemetry timeouts and logs control discrepancies when hardware/simulator feedback diverges from commands.
5. **Short-Term Load Forecasting & Dispatch:**
   - Trains a **Random Forest Regressor** (`scikit-learn`) using lag and calendar features with strict chronological train/test splitting to prevent data leakage (evaluated via `MAE` and `RMSE` against a persistence baseline).
   - Generates load-shifting and BESS/EV dispatch recommendations executed through a closed-loop confirmation workflow (`Command -> ACK -> Reported State`).

---

## 3. Dataset Alignment & Scope Filtering

Three public datasets are used for complementary simulation and forecasting tasks. Out-of-scope records (industrial buildings, public EV chargers, harmonic distortion metrics, multi-home community aggregation) are filtered out prior to ingestion:

| Dataset | In-Scope Usage | Filtered Out-of-Scope Fields |
| :--- | :--- | :--- |
| **Pecan Street (1-min)** | Single-home `Real Power` (`Main Panel`, `Solar`, `HVAC`) for high-resolution load dynamics | `Total Harmonic Distortion`, `Phase Angle`, `Apparent Power`; synthetic voltage added for DC telemetry compatibility |
| **OPSD Household Data (15/60-min)** | `residential1`–`residential6` appliance and PV/EV time series for ML forecasting | `industrial1`–`industrial3` and `public1`–`public2` commercial/school profiles; flagged `interpolated` gaps handled explicitly |
| **Energy Community & EV (15-min)** | Single representative prosumer profile (`Load`, `PV`, `BESS`, `EV1`, tariffs) for EMS scenario testing | 250-player community P2P aggregation, second vehicle (`EV2`), and 84 public `MOBIe` charging stations |

---
## 4. Project structure
hems-digital-twin/
├── README.md                          # Project overview, architecture, scope & quickstart (English)
├── requirements.txt                   # Python dependencies (pandas, numpy, scikit-learn, paho-mqtt, fastapi, pyside6, mysql-connector-python)
├── .gitignore                         # Ignore raw large datasets, __pycache__, .env, local MySQL dumps
├── docs/
│   ├── architecture.md                # 6-layer system architecture, MQTT topics, REST API specs
│   ├── database_schema.md             # ERD and MySQL table/view/stored-procedure documentation
│   └── data_scope_audit.md            # Filtering rules for Pecan Street, OPSD, and Energy Community datasets
├── database/
│   └── schema.sql                     # MySQL DDL scripts (devices, telemetry, forecasts, twin_state, discrepancy_logs)
├── scripts/
│   └── prepare_in_scope_data.py       # Data cleaning & scope-filtering pipeline for the 3 raw datasets
├── src/
│   ├── simulator/
│   │   └── telemetry_publisher.py     # Simulates residential sensors/loads & publishes JSON over MQTT
│   ├── backend/
│   │   ├── main.py                    # FastAPI REST endpoints for Desktop GUI
│   │   ├── mqtt_worker.py             # Subscribes to telemetry/ACK topics & validates payloads
│   │   ├── digital_twin.py            # Desired vs. Reported state sync & stale/discrepancy detector
│   │   └── ems_scheduler.py           # Rule-based / optimization load & BESS/EV dispatch engine
│   ├── ml/
│   │   ├── train_forecast.py          # Chronological Random Forest training & baseline comparison (MAE/RMSE)
│   │   └── feature_engineering.py     # Lag features & cyclical time encodings
│   └── desktop_app/
│       └── app.py                     # PySide6 GUI for real-time monitoring, forecasts & closed-loop control
└── tests/
    ├── test_digital_twin.py           # Unit tests for state sync and timeout discrepancy detection
    └── test_ems_balance.py            # Unit tests for household power balance constraints
    
## 5. Quickstart

```bash
# 1. Clone repository and install dependencies
git clone [https://github.com/](https://github.com/)<your-username>/hems-digital-twin.git
cd hems-digital-twin
pip install -r requirements.txt

# 2. Filter raw datasets to single-household HEMS scope
python scripts/prepare_in_scope_data.py

# 3. Initialize MySQL schema
mysql -u root -p < database/schema.sql

# 4. Run MQTT telemetry simulator, FastAPI backend, and PySide6 GUI
python src/backend/main.py
python src/simulator/telemetry_publisher.py
python src/desktop_app/app.py
