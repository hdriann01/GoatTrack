"""Uji alur unggahan CSV melalui HTTP dan MariaDB terpisah."""

import json
import re
import secrets
import socket
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch

import httpx
import uvicorn
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import processing_worker
from api import sensor_files as sensor_file_api
from auth import get_current_user
from database import engine, get_connection
from device_registration import register_device
from feature_schemas import DeviceWrite
from main import app
from schemas import UserRead
from services import sensor_storage
from services.processing_results import persist_classification
from settings import BASE_DIR, get_settings

TABLES = (
    "users", "goats", "goat_photos", "devices", "sessions",
    "sensor_files", "predictions", "activity_summaries",
)
UPLOAD = "/api/v1/sensor-files"


@contextmanager
def isolated_database():
    name = "goattrack_test14_" + secrets.token_hex(6)
    assert re.fullmatch(r"goattrack_test14_[0-9a-f]{12}", name)

    with engine.connect() as admin:
        definitions = [
            admin.exec_driver_sql(f"SHOW CREATE TABLE `{table}`").one()[1]
            for table in TABLES
        ]
        admin.exec_driver_sql(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")

    test_engine = create_engine(get_settings().database_url.set(database=name))
    try:
        with test_engine.begin() as db:
            for definition in definitions:
                db.exec_driver_sql(definition)
        yield test_engine
    finally:
        test_engine.dispose()
        with engine.connect() as admin:
            admin.exec_driver_sql(f"DROP DATABASE `{name}`")


@contextmanager
def local_http():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]

        server = uvicorn.Server(
            uvicorn.Config(app, lifespan="off", log_level="warning")
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()

        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.05)
            assert server.started, "FastAPI uji gagal mulai."

            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", timeout=15, trust_env=False
            ) as client:
                yield client
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def fixture(test_engine):
    with test_engine.begin() as db:
        db.exec_driver_sql("""
            INSERT INTO users (id, name, email, password_hash)
            VALUES (1, 'Penguji', 'uji14@example.invalid', 'unused')
        """)
        db.exec_driver_sql("""
            INSERT INTO goats (goat_id, name_or_tag, gender)
            VALUES (1, 'Kambing simulasi', 'Betina')
        """)
        devices = [
            register_device(db, DeviceWrite(id=device_id, mac_address=mac))
            for device_id, mac in (
                ("UJI14-COLLAR", "02:00:00:00:14:01"),
                ("UJI14-LAIN", "02:00:00:00:14:02"),
            )
        ]
        db.exec_driver_sql("""
            INSERT INTO sessions (
                id, device_id, goat_id, created_by, start_time,
                end_time, end_time_bound, status
            ) VALUES (
                1, 'UJI14-COLLAR', 1, 1, '2026-01-01 00:00:00',
                '2026-01-01 02:00:00', '2026-01-01 02:00:00', 'Completed'
            )
        """)

    return [
        {"X-Device-ID": device.id, "X-Device-Token": device.credential}
        for device in devices
    ]


def expect(response, code):
    assert response.status_code == code, (response.status_code, response.text)
    return response.json()


def check_stalled_upload(client, owner):
    body = (
        b'--uji-idle\r\nContent-Disposition: form-data; name="file"; '
        b'filename="uji-idle.csv"\r\nContent-Type: text/csv\r\n\r\n'
        b'sample_index,timestamp_ms,ax,ay,az,gx,gy,gz\n'
    )
    headers = {
        **owner,
        "Host": client.base_url.host,
        "Connection": "close",
        "Content-Type": "multipart/form-data; boundary=uji-idle",
        "Content-Length": str(len(body) + 4096),
    }
    request = f"POST {UPLOAD} HTTP/1.1\r\n"
    request += "".join(f"{name}: {value}\r\n" for name, value in headers.items())
    with (
        patch.object(sensor_file_api, "BODY_IDLE_TIMEOUT_SECONDS", 0.25),
        socket.create_connection((client.base_url.host, client.base_url.port), timeout=3) as peer,
        peer.makefile("rb") as response,
    ):
        peer.sendall(request.encode("ascii") + b"\r\n" + body)
        assert response.readline().split()[1] == b"408"


def run_checks(test_engine, storage_dir):
    owner, other_device = fixture(test_engine)

    with (BASE_DIR.parent.parent / "GT_00006.csv").open("rb") as source:
        csv = b"".join(islice(source, 3001))

    anchor_ms = int(csv.splitlines()[1].split(b",")[1])
    checksum = sha256(csv).hexdigest()
    metadata = {
        "schema_version": "goattrack.sensor-upload.v1",
        "device_id": owner["X-Device-ID"],
        "boot_id": "uji-http-tahap14",
        "file_sequence": 1,
        "firmware_version": "fixture-uji14",
        "file_sha256": checksum,
        "time_reference": {
            "anchor_timestamp_ms": anchor_ms,
            "anchor_utc": "2026-01-01T00:30:00.000Z",
            "source": "manual_verified",
            "uncertainty_ms": 500,
        },
    }

    def test_connection():
        with test_engine.connect() as db:
            yield db

    with (
        patch.dict(app.dependency_overrides, {get_connection: test_connection}),
        patch.object(sensor_storage, "STORAGE_DIR", storage_dir),
        patch.object(processing_worker, "STORAGE_DIR", storage_dir),
        local_http() as client,
    ):
        def send(headers, body=csv, meta=metadata):
            return client.post(
                UPLOAD,
                headers=headers,
                files={"file": ("GT_00006_uji.csv", body, "text/csv")},
                data={"metadata": json.dumps(meta)},
            )

        paths = expect(client.get("/openapi.json"), 200)["paths"]
        operations = paths[UPLOAD]["post"]
        multipart = operations["requestBody"]["content"]["multipart/form-data"]
        assert set(multipart["schema"]["required"]) == {"file", "metadata"}
        assert {"200", "202", "401", "409", "422"} <= set(operations["responses"])
        assert "get" in paths[f"{UPLOAD}/{{sensor_file_id}}"]
        print("OpenAPI: POST, GET, respons dan multipart terdaftar.")

        check_stalled_upload(client, owner)
        with test_engine.connect() as check_db:
            assert check_db.scalar(text("SELECT COUNT(*) FROM sensor_files")) == 0
        assert not list(storage_dir.iterdir())
        print("Unggahan berhenti di tengah: 408 | tidak ada CSV tersimpan.")

        token = owner["X-Device-Token"]
        wrong_token = ("B" if token[0] == "A" else "A") + token[1:]
        expect(send({**owner, "X-Device-Token": wrong_token}), 401)

        broken = b"header_salah\n1,0,0,0,1,0,0,0\n"
        broken_metadata = {
            **metadata,
            "file_sequence": 2,
            "file_sha256": sha256(broken).hexdigest(),
        }
        error = expect(send(owner, broken, broken_metadata), 422)
        assert error["detail"]["code"] == "invalid_header"
        expect(send(owner, meta={**metadata, "file_sha256": "0" * 64}), 422)
        print("Token salah: 401 | CSV rusak dan SHA-256 salah: 422.")

        receipt = expect(send(owner), 202)
        file_id = receipt["sensor_file_id"]
        status_url = receipt["status_url"]
        assert receipt["stored"] and not receipt["duplicate"]
        assert receipt["processing_status"] == "Pending"
        assert receipt["file_sha256"] == checksum and status_url == f"{UPLOAD}/{file_id}"

        pending = expect(client.get(status_url, headers=owner), 200)
        assert pending["processing_status"] == "Pending"
        assert pending["accepted_windows"] is None and pending["session_id"] is None
        expect(client.get(status_url, headers=other_device), 404)
        print("Unggahan: 202 | GET pemilik: Pending | collar lain: 404.")

        with test_engine.connect() as worker_db:
            assert processing_worker.process_next(worker_db, persist_classification)

        final = expect(client.get(status_url, headers=owner), 200)
        assert final["processing_status"] == "Processed", final
        assert final["session_id"] == 1 and final["model_version"]
        assert final["accepted_windows"] == 22 and final["skipped_windows"] == 3
        assert final["reason_code"] is None
        assert datetime.fromisoformat(final["recording_start_at"]).utcoffset() == timedelta(0)
        assert "file_path" not in final and "upload_metadata" not in final

        duplicate = expect(send(owner), 200)
        assert duplicate["sensor_file_id"] == file_id
        assert duplicate["stored"] and duplicate["duplicate"]
        assert duplicate["processing_status"] == "Processed"
        expect(send(owner, meta={**metadata, "firmware_version": "berubah"}), 409)

    with test_engine.connect() as db:
        saved = db.execute(text("SELECT id, file_path FROM sensor_files")).one()
        assert saved.id == file_id and Path(saved.file_path).read_bytes() == csv
        assert len(list(storage_dir.glob("*.csv"))) == 1

        predictions = db.execute(text("""
            SELECT COUNT(*), MIN(session_id), MAX(session_id),
                   MIN(sensor_file_id), MAX(sensor_file_id), COUNT(DISTINCT model_version),
                   SUM(TIMESTAMPDIFF(MICROSECOND, window_start_time, window_end_time))
            FROM predictions
        """)).one()
        assert tuple(predictions) == (22, 1, 1, file_id, file_id, 1, 110_000_000)

        summary = db.execute(text("""
            SELECT session_id, model_version, valid_duration_seconds
            FROM activity_summaries
        """)).one()
        assert tuple(summary) == (1, final["model_version"], 110)

    print("GET: Processed | 22 window valid | 3 window dilewati | 110 detik.")
    print("Duplikat: 200 dengan ID sama | konflik: 409 | tetap satu CSV.")


def check_upload_pause(test_engine, storage_dir):
    with test_engine.begin() as db:
        device = register_device(
            db, DeviceWrite(id="UJI-JEDA", mac_address="02:00:00:00:14:03")
        )
        db.exec_driver_sql("""
            INSERT INTO goats (goat_id, name_or_tag, gender)
            VALUES (2, 'Kambing setelah pindah collar', 'Betina')
        """)
        db.exec_driver_sql("""
            INSERT INTO sessions (
                device_id, goat_id, created_by, start_time,
                end_time, end_time_bound, status
            ) VALUES
                ('UJI-JEDA', 1, 1, '2026-01-01 15:00:00',
                 '2026-01-01 15:59:45', '2026-01-01 15:59:45', 'Completed'),
                ('UJI-JEDA', 2, 1, '2026-01-01 15:59:45',
                 '2026-01-01 18:00:00', '2026-01-01 18:00:00', 'Completed')
        """)

    with (BASE_DIR.parent.parent / "GT_00006.csv").open("rb") as source:
        csv = bytearray(source.readline())
        for line in islice(source, 3000):
            index, stamp, axes = line.split(b",", 2)
            csv.extend(b"%d,%d,%s" % (int(index) + 90000, int(stamp) + 3_600_000, axes))

    first_ms = int(csv.splitlines()[1].split(b",")[1])
    metadata = {
        "schema_version": "goattrack.sensor-upload.v1",
        "device_id": device.id,
        "boot_id": "uji-jeda",
        "file_sequence": 2,
        "firmware_version": "fixture-jeda",
        "file_sha256": sha256(csv).hexdigest(),
        "time_reference": {
            "anchor_timestamp_ms": first_ms,
            "anchor_utc": "2026-01-01T16:00:30.000Z",
            "source": "manual_verified",
            "uncertainty_ms": 500,
        },
        "upload_pause": {"start_ms": first_ms - 60_000, "end_ms": first_ms},
    }

    def test_connection():
        with test_engine.connect() as db:
            yield db

    def user():
        return UserRead(id=1, name="Penguji", email="uji14@example.invalid")

    with (
        patch.dict(app.dependency_overrides, {
            get_connection: test_connection, get_current_user: user,
        }),
        patch.object(sensor_storage, "STORAGE_DIR", storage_dir),
        patch.object(processing_worker, "STORAGE_DIR", storage_dir),
        local_http() as client,
    ):
        def send(meta):
            return client.post(
                UPLOAD,
                headers={"X-Device-ID": device.id, "X-Device-Token": device.credential},
                files={"file": ("GT_uji_jeda.csv", bytes(csv), "text/csv")},
                data={"metadata": json.dumps(meta)},
            )

        expect(send({**metadata, "upload_pause": {"start_ms": 1, "end_ms": 2}}), 422)
        uploaded = expect(send(metadata), 202)
        assert expect(send(metadata), 200)["sensor_file_id"] == uploaded["sensor_file_id"]
        expect(send({
            **metadata,
            "upload_pause": {"start_ms": first_ms - 61_000, "end_ms": first_ms},
        }), 409)
        with test_engine.connect() as worker_db:
            assert processing_worker.process_next(worker_db, persist_classification)

        def summary(goat, date):
            return expect(client.get(
                "/api/v1/activity-summary", params={"goat_id": goat, "date": date},
            ), 200)

        assert summary(1, "2026-01-01")["upload_pause_seconds"] == 15
        assert summary(1, "2026-01-02")["upload_pause_seconds"] == 0
        assert summary(2, "2026-01-01")["upload_pause_seconds"] == 15
        after_midnight = summary(2, "2026-01-02")
        assert after_midnight["upload_pause_seconds"] == 30
        assert after_midnight["valid_duration_seconds"] == 110
        assert len(after_midnight["activities"]) == 5
    print("Jeda: duplikasi aman, terbagi menurut tanggal WITA dan penggunaan collar.")


def main():
    with isolated_database() as test_engine, TemporaryDirectory(prefix="goattrack-test14-") as folder:
        storage_dir = Path(folder).resolve()
        run_checks(test_engine, storage_dir)
        check_upload_pause(test_engine, storage_dir)
    print("Uji tahap 14 berhasil.")


if __name__ == "__main__":
    main()
