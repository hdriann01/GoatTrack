"""Siapkan FastAPI dan data simulasi untuk memeriksa Flutter Web."""

import json
from hashlib import sha256
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

import test_sensor_api as support
from auth import password_hasher
from processing_worker import process_next
from services.processing_results import persist_classification

EMAIL = "uji14@example.invalid"
PASSWORD = "GoatTrack-Uji15-Browser"
WEB_ORIGIN = "http://127.0.0.1:8151"
TEST_DATE = "2026-01-02"


def prepare_session(db_engine):
    owner, _ = support.fixture(db_engine)
    with db_engine.begin() as db:
        db.execute(
            text("UPDATE users SET password_hash = :hash WHERE id = 1"),
            {"hash": password_hasher.hash(PASSWORD)},
        )
        db.exec_driver_sql("""
            INSERT INTO goats (goat_id, name_or_tag, gender)
            VALUES (2, 'Kambing tanpa rekaman', 'Betina')
        """)
        db.exec_driver_sql("""
            UPDATE sessions
            SET end_time = '2026-01-02 02:00:00',
                end_time_bound = '2026-01-02 02:00:00'
            WHERE id = 1
        """)
    return owner


def prepare_recording(client, db_engine, owner):
    path = support.BASE_DIR.parent.parent / "GT_00006.csv"
    with path.open("rb") as source:
        csv = b"".join(islice(source, 3001))

    metadata = {
        "schema_version": "goattrack.sensor-upload.v1",
        "device_id": owner["X-Device-ID"],
        "boot_id": "simulasi-flutter-web-15",
        "file_sequence": 1,
        "firmware_version": "uji-tahap15",
        "file_sha256": sha256(csv).hexdigest(),
        "time_reference": {
            "anchor_timestamp_ms": int(csv.splitlines()[1].split(b",")[1]),
            "anchor_utc": "2026-01-01T16:00:00.000Z",
            "source": "manual_verified",
            "uncertainty_ms": 500,
        },
    }
    response = client.post(
        support.UPLOAD,
        headers=owner,
        files={"file": ("uji15.csv", csv, "text/csv")},
        data={"metadata": json.dumps(metadata)},
    )
    receipt = support.expect(response, 202)

    with db_engine.connect() as db:
        assert process_next(db, persist_classification)

    status = support.expect(client.get(receipt["status_url"], headers=owner), 200)
    assert status["processing_status"] == "Processed", status


def show_expected(client):
    login = support.expect(client.post(
        "/login/",
        json={"email": EMAIL, "password": PASSWORD},
        headers={"Origin": WEB_ORIGIN},
    ), 200)
    headers = {
        "Authorization": f"Bearer {login['access_token']}",
        "Origin": WEB_ORIGIN,
    }

    def summary(goat_id, date):
        response = client.get(
            "/api/v1/activity-summary",
            params={"goat_id": goat_id, "date": date},
            headers=headers,
        )
        assert response.headers["access-control-allow-origin"] == WEB_ORIGIN
        return support.expect(response, 200)

    result = summary(1, TEST_DATE)
    assert result["has_data"] and result["display_timezone"] == "Asia/Makassar"
    assert len(result["activities"]) == 5
    assert result["valid_duration_seconds"] == 110
    assert not summary(1, "2026-01-01")["has_data"]
    assert not summary(2, TEST_DATE)["has_data"]

    devices = support.expect(client.get("/api/v1/devices", headers=headers), 200)
    collar = next(row for row in devices["items"] if row["id"] == "UJI14-COLLAR")
    assert collar["last_received_at"] is not None

    print(f"\nAPI_BASE_URL = {str(client.base_url).rstrip('/')}")
    print(f"Email uji = {EMAIL}")
    print(f"Kata sandi uji = {PASSWORD}")
    print(f"Dashboard: Kambing simulasi | {TEST_DATE} WITA")
    for activity in result["activities"]:
        seconds = activity["duration_seconds"]
        print(f"  {activity['label']}: {seconds / 60:.2f} menit ({seconds:g} detik)")
    print("  Total valid: 1 menit 50 detik")
    print(f"Perangkat: UJI14-COLLAR | diterima UTC {collar['last_received_at']}")


def main():
    with (
        patch.object(support, "TABLES", (*support.TABLES, "care_logs")),
        support.isolated_database() as db_engine,
        TemporaryDirectory(prefix="goattrack-test15-") as folder,
    ):
        owner = prepare_session(db_engine)
        storage_dir = Path(folder).resolve()
        app = support.app

        def test_connection():
            with db_engine.connect() as db:
                yield db

        web_app = CORSMiddleware(
            app,
            allow_origins=[WEB_ORIGIN],
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
        )

        with (
            patch.object(support, "app", web_app),
            patch.dict(app.dependency_overrides, {
                support.get_connection: test_connection,
            }),
            patch.object(support.sensor_storage, "STORAGE_DIR", storage_dir),
            patch.object(support.processing_worker, "STORAGE_DIR", storage_dir),
            support.local_http() as client,
        ):
            prepare_recording(client, db_engine, owner)
            show_expected(client)
            input("\nTekan Enter setelah selesai memeriksa Flutter Web. ")


if __name__ == "__main__":
    main()