"""OOP application classes and direct JSON/CSV persistence."""

import csv
import json
import re
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path


class RegistrationError(Exception):
    """Base exception for registration failures."""


class StorageError(Exception):
    """Raised when persistent JSON or CSV data cannot be used."""


class ValidationError(RegistrationError, ValueError):
    """Raised for invalid customer or SIM details."""


class DuplicateSIMError(RegistrationError):
    """Raised for duplicate SIM numbers."""


class SIMLimitExceededError(RegistrationError):
    """Raised when the four-SIM limit has been exceeded."""


class Displayable(ABC):
    """A small polymorphic display interface."""

    @abstractmethod
    def display_details(self):
        """Return human-readable object details."""


class Customer(Displayable):
    """A customer profile."""

    def __init__(self, full_name, national_id, contact_number, email=""):
        self._full_name = str(full_name).strip()
        self._national_id = str(national_id).strip()
        self._contact_number = str(contact_number).strip()
        self._email = str(email).strip()
        self.validate()

    @property
    def full_name(self):
        return self._full_name

    @property
    def national_id(self):
        return self._national_id

    @property
    def contact_number(self):
        return self._contact_number

    @property
    def email(self):
        return self._email

    def validate(self):
        if len(self.full_name) < 2:
            raise ValidationError("Enter a full name of at least two characters.")
        if not re.fullmatch(r"[A-Za-z0-9-]{5,20}", self.national_id):
            raise ValidationError(
                "The national identification number must be 5–20 letters or digits."
            )
        if len(self.contact_number) < 7:
            raise ValidationError("Enter a valid contact number.")
        if self.email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.email):
            raise ValidationError("Enter a valid email address.")
        return True

    def display_details(self):
        return (
            f"{self.full_name} (ID: {self.national_id}, "
            f"Contact: {self.contact_number})"
        )

    def to_dict(self):
        return {
            "full_name": self.full_name,
            "national_id": self.national_id,
            "contact_number": self.contact_number,
            "email": self.email,
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            data["full_name"],
            data["national_id"],
            data["contact_number"],
            data.get("email", ""),
        )


class SIMCard(Displayable):
    """A registered or unregistered SIM card."""

    PROVIDERS = ("Safaricom", "Airtel", "Telkom")

    def __init__(self, sim_number, provider, active=True):
        self._sim_number = str(sim_number).strip()
        self._provider = str(provider).strip()
        self._active = bool(active)
        self.validate()

    @property
    def sim_number(self):
        return self._sim_number

    @property
    def provider(self):
        return self._provider

    @property
    def active(self):
        return self._active

    def validate(self):
        if not re.fullmatch(r"\d{7,20}", self.sim_number):
            raise ValidationError("The SIM number must contain 7–20 digits.")
        if self.provider not in self.PROVIDERS:
            raise ValidationError("Choose Safaricom, Airtel or Telkom.")
        return True

    def activate(self):
        self._active = True

    def deactivate(self):
        self._active = False

    def display_details(self):
        status = "Active" if self.active else "Inactive"
        return f"{self.provider} SIM {self.sim_number} ({status})"

    def to_dict(self):
        return {
            "sim_number": self.sim_number,
            "provider": self.provider,
            "active": self.active,
        }

    @classmethod
    def from_dict(cls, data):
        return cls(data["sim_number"], data["provider"], data.get("active", True))


def current_timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_collection(data_directory, collection_name):
    filenames = {
        "customers": "customers.json",
        "sim_cards": "sim_cards.json",
        "alerts": "alerts.json",
    }
    filename = filenames.get(collection_name)
    if filename is None:
        raise ValueError(f"Unknown data collection: {collection_name}")

    path = data_directory / filename
    try:
        with path.open("r", encoding="utf-8") as data_file:
            records = json.load(data_file)
    except FileNotFoundError:
        save_collection(data_directory, collection_name, [])
        return []
    except PermissionError as error:
        raise StorageError(f"Permission denied reading {filename}.") from error
    except json.JSONDecodeError as error:
        raise StorageError(f"{filename} contains invalid JSON.") from error
    except UnicodeError as error:
        raise StorageError(f"{filename} is not valid UTF-8 text.") from error
    except OSError as error:
        raise StorageError(f"Unable to read {filename}: {error}") from error

    if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
        raise StorageError(f"{filename} must contain a JSON list of records.")
    return records


def save_collection(data_directory, collection_name, records):
    filenames = {
        "customers": "customers.json",
        "sim_cards": "sim_cards.json",
        "alerts": "alerts.json",
    }
    filename = filenames.get(collection_name)
    if filename is None:
        raise ValueError(f"Unknown data collection: {collection_name}")
    if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
        raise TypeError("A data collection must be a list of dictionaries.")

    try:
        safe_records = json.loads(json.dumps(records, ensure_ascii=False))
        with (data_directory / filename).open("w", encoding="utf-8") as data_file:
            json.dump(safe_records, data_file, indent=2, ensure_ascii=False)
            data_file.write("\n")
    except PermissionError as error:
        raise StorageError(f"Permission denied writing {filename}.") from error
    except (TypeError, ValueError) as error:
        raise StorageError(f"Unable to serialize {filename}: {error}") from error
    except OSError as error:
        raise StorageError(f"Unable to write {filename}: {error}") from error


class FraudDetection:
    """Checks fraud rules and records alerts."""

    MAX_SIM_CARDS = 4

    def __init__(self, data_directory):
        self.data_directory = data_directory

    def check_duplicate_identification_number(self, national_id):
        customers = load_collection(self.data_directory, "customers")
        return next(
            (customer for customer in customers if customer.get("national_id") == national_id),
            None,
        )

    def check_duplicate_sim(self, sim_number):
        cards = load_collection(self.data_directory, "sim_cards")
        return any(card.get("sim_number") == sim_number for card in cards)

    def count_sim_cards(self, national_id):
        cards = load_collection(self.data_directory, "sim_cards")
        return sum(1 for card in cards if card.get("national_id") == national_id)

    def flag_registration(self, national_id, sim_number, provider, reason):
        alerts = load_collection(self.data_directory, "alerts")
        alert = {
            "alert_id": str(uuid.uuid4()),
            "national_id": national_id,
            "sim_number": sim_number,
            "provider": provider,
            "reason": reason,
            "created_at": current_timestamp(),
            "status": "Pending",
            "decision": "",
            "resolved_by": "",
            "resolved_at": "",
        }
        alerts.append(alert)
        save_collection(self.data_directory, "alerts", alerts)
        return alert

    def enforce_rules(self, national_id, sim_number, provider):
        if self.check_duplicate_sim(sim_number):
            self.flag_registration(
                national_id, sim_number, provider, "SIM number is already registered."
            )
            raise DuplicateSIMError("That SIM number is already registered.")
        if self.count_sim_cards(national_id) >= self.MAX_SIM_CARDS:
            self.flag_registration(
                national_id,
                sim_number,
                provider,
                "Attempted to register more than four SIM cards for this ID.",
            )
            raise SIMLimitExceededError(
                "This identification number already has four registered SIM cards."
            )


class SIMRegistration:
    """Registers customers and SIM cards and searches records."""

    def __init__(self, data_directory, fraud_detection):
        self.data_directory = data_directory
        self.fraud_detection = fraud_detection

    def register_sim(self, customer_data, sim_data):
        national_id = str(customer_data.get("national_id", "")).strip()
        existing = self.fraud_detection.check_duplicate_identification_number(national_id)
        customer = Customer.from_dict(existing) if existing else Customer(
            customer_data.get("full_name", ""),
            national_id,
            customer_data.get("contact_number", ""),
            customer_data.get("email", ""),
        )
        sim = SIMCard(sim_data.get("sim_number", ""), sim_data.get("provider", ""))
        self.fraud_detection.enforce_rules(customer.national_id, sim.sim_number, sim.provider)

        if not existing:
            customers = load_collection(self.data_directory, "customers")
            customers.append(customer.to_dict())
            save_collection(self.data_directory, "customers", customers)

        cards = load_collection(self.data_directory, "sim_cards")
        cards.append({
            **sim.to_dict(),
            "national_id": customer.national_id,
            "registered_at": current_timestamp(),
        })
        save_collection(self.data_directory, "sim_cards", cards)
        return {
            "customer": customer.to_dict(),
            "sim": sim.to_dict(),
            "existing_customer": bool(existing),
        }

    def view_records(self):
        customers = {
            item["national_id"]: item
            for item in load_collection(self.data_directory, "customers")
        }
        records = []
        for card in load_collection(self.data_directory, "sim_cards"):
            customer = customers.get(card.get("national_id"), {})
            records.append({
                "full_name": customer.get("full_name", "Unknown customer"),
                "national_id": card.get("national_id", ""),
                "contact_number": customer.get("contact_number", ""),
                "email": customer.get("email", ""),
                "sim_number": card.get("sim_number", ""),
                "provider": card.get("provider", ""),
                "status": "Active" if card.get("active", True) else "Inactive",
                "registered_at": card.get("registered_at", ""),
            })
        return records

    def search_records(self, search_term=""):
        term = search_term.strip().casefold()
        records = self.view_records()
        if not term:
            return records
        return [
            record for record in records
            if any(
                term in str(record.get(field, "")).casefold()
                for field in ("full_name", "national_id", "sim_number")
            )
        ]


class Administrator:
    """Reviews alerts and generates CSV reports."""

    def __init__(self, data_directory, registration_service):
        self.data_directory = data_directory
        self.registration_service = registration_service

    def view_registration_records(self, search_term=""):
        return self.registration_service.search_records(search_term)

    def view_fraud_alerts(self):
        alerts = load_collection(self.data_directory, "alerts")
        return sorted(alerts, key=lambda alert: alert.get("created_at", ""), reverse=True)

    def resolve_alert(self, alert_id, decision, administrator_name="Administrator"):
        decision = str(decision).strip()
        if len(decision) < 3:
            raise ValidationError("Enter an administrator decision of at least 3 characters.")
        alerts = load_collection(self.data_directory, "alerts")
        alert = next((item for item in alerts if item.get("alert_id") == alert_id), None)
        if alert is None:
            raise ValueError("The selected fraud alert could not be found.")
        if alert.get("status") == "Resolved":
            raise ValueError("This fraud alert has already been resolved.")
        alert.update({
            "status": "Resolved",
            "decision": decision,
            "resolved_by": str(administrator_name).strip() or "Administrator",
            "resolved_at": current_timestamp(),
        })
        save_collection(self.data_directory, "alerts", alerts)
        return alert

    def generate_report(self):
        records = self.registration_service.view_records()
        fields = (
            "full_name", "national_id", "contact_number", "email",
            "sim_number", "provider", "status", "registered_at",
        )
        registration_path = self.data_directory / "registration_records.csv"
        try:
            with registration_path.open("w", newline="", encoding="utf-8") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=fields)
                writer.writeheader()
                writer.writerows(records)
        except (OSError, csv.Error, TypeError, ValueError) as error:
            raise StorageError(f"Unable to export registration records: {error}") from error

        provider_totals = {}
        try:
            with registration_path.open("r", newline="", encoding="utf-8") as csv_file:
                csv_records = list(csv.DictReader(csv_file))
        except (OSError, csv.Error, UnicodeError) as error:
            raise StorageError(f"Unable to read registration CSV: {error}") from error

        for record in csv_records:
            provider = record.get("provider", "Unknown")
            provider_totals[provider] = provider_totals.get(provider, 0) + 1

        report_path = self.data_directory / "registration_report.csv"
        try:
            with report_path.open("w", newline="", encoding="utf-8") as csv_file:
                writer = csv.writer(csv_file)
                writer.writerow(("Provider", "Registered SIM cards"))
                for provider, total in provider_totals.items():
                    writer.writerow((provider, total))
            with report_path.open("r", newline="", encoding="utf-8") as csv_file:
                report_rows = list(csv.reader(csv_file))
        except (OSError, csv.Error, UnicodeError) as error:
            raise StorageError(f"Unable to write or read the report: {error}") from error

        return {
            "registration_count": len(csv_records),
            "provider_totals": provider_totals,
            "report_rows": report_rows,
            "registration_path": registration_path,
            "report_path": report_path,
        }


class Main:
    """Coordinates all six mandatory OOP classes and direct file persistence."""

    def __init__(self, data_directory=None):
        self.data_directory = Path(data_directory or Path(__file__).parent / "data")
        try:
            self.data_directory.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise StorageError(f"Unable to access the data directory: {error}") from error
        self.fraud_detection = FraudDetection(self.data_directory)
        self.registration = SIMRegistration(self.data_directory, self.fraud_detection)
        self.administrator = Administrator(self.data_directory, self.registration)

    def load_collection(self, collection_name):
        return load_collection(self.data_directory, collection_name)

    def save_collection(self, collection_name, records):
        save_collection(self.data_directory, collection_name, records)

    def dashboard_summary(self):
        customers = load_collection(self.data_directory, "customers")
        cards = load_collection(self.data_directory, "sim_cards")
        alerts = load_collection(self.data_directory, "alerts")
        return {
            "customer_count": len(customers),
            "sim_count": len(cards),
            "active_count": sum(1 for card in cards if card.get("active", True)),
            "alert_count": sum(1 for alert in alerts if alert.get("status") == "Pending"),
        }

    def register_sim(self, customer_data, sim_data):
        return self.registration.register_sim(customer_data, sim_data)

    def view_records(self, search_term=""):
        return self.administrator.view_registration_records(search_term)

    def view_alerts(self):
        return self.administrator.view_fraud_alerts()

    def resolve_alert(self, alert_id, decision, administrator_name="Administrator"):
        return self.administrator.resolve_alert(alert_id, decision, administrator_name)

    def generate_report(self):
        return self.administrator.generate_report()
