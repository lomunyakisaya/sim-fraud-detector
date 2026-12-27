# SIM Registration and Fraud Detection System

A small Flask application demonstrating OOP, JSON persistence, CSV reporting, validation, and registration fraud checks.

## Setup

Use Python 3.10 or later. From the project directory, create and activate a virtual environment, then install Flask:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Start the application:

```powershell
python app.py
```

Open the local address printed by Flask (normally `http://127.0.0.1:8000`). Registration data is saved in `data\customers.json`, `data\sim_cards.json`, and `data\alerts.json`. CSV exports are generated in the same data directory.

Run the focused tests with:

```powershell
python -m unittest -v
```

## Class responsibilities

- `Customer` and `SIMCard` validate and represent their own data. Both implement `Displayable.display_details()`.
- `SIMRegistration` associates customer profiles with SIM cards and provides searchable records.
- `FraudDetection` rejects duplicate SIM numbers, enforces the four-SIM limit, and stores review alerts.
- `Administrator` reviews and resolves alerts and generates CSV reports.
- `Main` constructs and connects the services used by Flask.

The application has no database or frontend framework dependency. JSON files are the persistent store; registration and provider-summary reports are CSV files.
"# sim-fraud-detector" 
