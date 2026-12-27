"""Focused tests for SIM registration, persistence, fraud rules, and CSV reports."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

from services import (
    DuplicateSIMError,
    Main,
    SIMLimitExceededError,
    StorageError,
    ValidationError,
)


class SIMSystemTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.data_directory = Path(self.temp_directory.name)
        self.system = Main(self.data_directory)
        self.customer_data = {
            "full_name": "Amina Njeri",
            "national_id": "12345678",
            "contact_number": "0712345678",
            "email": "amina@example.org",
        }

    def tearDown(self):
        self.temp_directory.cleanup()

    def register(self, sim_number, customer_data=None, provider="Safaricom"):
        return self.system.register_sim(
            customer_data or self.customer_data,
            {"sim_number": sim_number, "provider": provider},
        )

    def test_successful_registration_and_existing_customer_reuse(self):
        self.register("0712345671")
        second = self.register(
            "0712345672",
            {
                **self.customer_data,
                "full_name": "Changed Name",
                "contact_number": "0798765432",
            },
        )
        customers = self.system.load_collection("customers")
        self.assertTrue(second["existing_customer"])
        self.assertEqual(len(customers), 1)
        self.assertEqual(customers[0]["full_name"], "Amina Njeri")

    def test_duplicate_sim_is_rejected_and_alerted(self):
        self.register("0712345671")
        with self.assertRaises(DuplicateSIMError):
            self.register("0712345671")
        alerts = self.system.view_alerts()
        self.assertEqual(len(alerts), 1)
        self.assertIn("already registered", alerts[0]["reason"])

    def test_fourth_sim_is_allowed_and_fifth_is_flagged(self):
        for suffix in range(1, 5):
            self.register(f"071234567{suffix}")
        self.assertEqual(self.system.dashboard_summary()["sim_count"], 4)
        with self.assertRaises(SIMLimitExceededError):
            self.register("0712345680")
        alerts = self.system.view_alerts()
        self.assertEqual(len(alerts), 1)
        self.assertIn("more than four", alerts[0]["reason"])
        self.assertEqual(self.system.dashboard_summary()["sim_count"], 4)

    def test_invalid_customer_information_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.register("0712345671", {**self.customer_data, "full_name": ""})

    def test_missing_json_file_initializes_empty_collection(self):
        system = Main(self.data_directory)
        self.assertEqual(system.load_collection("customers"), [])
        self.assertEqual(json.loads((self.data_directory / "customers.json").read_text()), [])

    def test_corrupted_json_is_reported_without_replacement(self):
        path = self.data_directory / "customers.json"
        path.write_text("{bad json", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.system.load_collection("customers")
        self.assertEqual(path.read_text(encoding="utf-8"), "{bad json")

    def test_non_utf8_json_is_reported(self):
        path = self.data_directory / "customers.json"
        path.write_bytes(b"\xff")
        with self.assertRaises(StorageError):
            self.system.load_collection("customers")

    def test_report_generates_readable_csv_exports(self):
        self.register("0712345671", provider="Safaricom")
        self.register("0712345672", provider="Airtel")
        report = self.system.generate_report()
        with report["registration_path"].open(newline="", encoding="utf-8") as csv_file:
            records = list(csv.DictReader(csv_file))
        with report["report_path"].open(newline="", encoding="utf-8") as csv_file:
            summary = list(csv.reader(csv_file))
        self.assertEqual(len(records), 2)
        self.assertEqual(report["provider_totals"], {"Safaricom": 1, "Airtel": 1})
        self.assertEqual(len(summary), 3)

    def test_administrator_can_resolve_alert(self):
        self.register("0712345671")
        with self.assertRaises(DuplicateSIMError):
            self.register("0712345671")
        alert = self.system.view_alerts()[0]
        resolved = self.system.resolve_alert(
            alert["alert_id"], "Confirmed existing SIM registration.", "Admin One"
        )
        self.assertEqual(resolved["status"], "Resolved")
        self.assertEqual(resolved["resolved_by"], "Admin One")

    def test_json_data_persists_after_restarting_application(self):
        self.register("0712345671")
        restarted_system = Main(self.data_directory)
        self.assertEqual(restarted_system.dashboard_summary()["sim_count"], 1)
        self.assertEqual(restarted_system.view_records()[0]["full_name"], "Amina Njeri")

    def test_flask_pages_registration_search_and_csv_download(self):
        import app as flask_application

        original_system = flask_application.system
        flask_application.system = Main(self.data_directory)
        flask_application.app.config["TESTING"] = True
        try:
            client = flask_application.app.test_client()
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(client.get("/register").status_code, 200)
            response = client.post(
                "/register",
                data={
                    **self.customer_data,
                    "sim_number": "0712345671",
                    "provider": "Safaricom",
                },
                follow_redirects=True,
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Amina Njeri", response.data)
            self.assertEqual(client.get("/records?q=12345678").status_code, 200)
            download = client.post("/reports")
            self.assertEqual(download.status_code, 200)
            self.assertIn("text/csv", download.mimetype)
            self.assertIn(b"sim_number", download.data)
            download.close()
        finally:
            flask_application.system = original_system


if __name__ == "__main__":
    unittest.main()
