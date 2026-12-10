"""Uji API pada schema sementara; tidak mengisi tabel aplikasi dengan data uji."""

import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import re
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)

import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from pydantic import ValidationError

from device_registration import register_device
from feature_schemas import DeviceWrite
from auth import password_hasher
from database import engine, get_connection
import main
from settings import get_settings

TABLES = (
    "users",
    "login_sessions",
    "goats",
    "devices",
    "sessions",
    "sensor_files",
    "predictions",
    "activity_summaries",
    "care_logs",
)
schema = "goattrack_test_" + secrets.token_hex(6)
assert re.fullmatch(r"goattrack_test_[0-9a-f]{12}", schema)
test_engine = create_engine(
    get_settings().database_url.set(database=schema),
    pool_pre_ping=True,
    connect_args={"init_command": "SET time_zone = '+00:00'"},
)
password = secrets.token_urlsafe(20)


def counts():
    with engine.connect() as c:
        return {t: c.execute(text("SELECT COUNT(*) FROM " + t)).scalar_one() for t in TABLES}


def test_connection():
    with test_engine.connect() as c:
        yield c


async def run():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=main.app),
        base_url="http://uji-fitur",
        trust_env=False,
    ) as client:

        async def req(method, path, body=None, code=200, headers=None):
            response = await client.request(method, path, json=body, headers=headers)
            assert response.status_code == code, (
                method,
                path,
                response.status_code,
                response.text,
            )
            return response.json() if response.content else None

        await req("GET", "/api/v1/goats", code=401)
        logged = await req(
            "POST", "/login/", {"email": "uji1@example.invalid", "password": password}
        )
        client.headers["Authorization"] = "Bearer " + logged["access_token"]
        assert logged["expires_in"] is None
        with test_engine.begin() as connection:
            connection.execute(
                text("UPDATE login_sessions SET created_at='2000-01-01' WHERE user_id=:id"),
                {"id": logged["user"]["id"]},
            )
        assert (await req("GET", "/auth/me"))["id"] == logged["user"]["id"]
        assert (await req("GET", "/api/v1/goats"))["items"] == []
        goat = await req(
            "POST",
            "/api/v1/goats",
            {
                "name_or_tag": "UJI-FITUR",
                "age_months": 12,
                "gender": "Betina",
                "physical_traits": "Uji terpisah",
            },
            201,
        )
        gid = goat["goat_id"]
        await req("POST", "/api/v1/goats", {"name_or_tag": " ", "gender": "Jantan"}, 422)
        goat = await req(
            "PUT",
            f"/api/v1/goats/{gid}",
            {
                "name_or_tag": "UJI-DIUBAH",
                "age_months": None,
                "gender": "Betina",
                "physical_traits": None,
            },
        )
        assert goat["name_or_tag"] == "UJI-DIUBAH" and goat["age_months"] is None
        assert goat["created_at"].endswith("Z")
        await req("GET", "/api/v1/goats/999999", code=404)
        await req("GET", "/api/v1/goats?limit=0", code=422)

        # Tim mendaftarkan perangkat melalui transaksi server, bukan API peternak.
        with test_engine.begin() as connection:
            registered = register_device(
                connection, DeviceWrite(id="UJI-NODE-1", mac_address="02:00:00:00:00:01")
            )
        assert len(registered.credential) >= 32
        listed = await req("GET", "/api/v1/devices")
        assert "credential" not in listed["items"][0] and "credential_hash" not in json.dumps(
            listed
        )
        await req(
            "POST",
            "/api/v1/devices",
            {"id": "DILARANG-DARI-APP", "mac_address": "02:00:00:00:00:03"},
            405,
        )
        assert (await req("GET", "/api/v1/devices"))["total"] == 1
        try:
            with test_engine.begin() as connection:
                register_device(
                    connection, DeviceWrite(id="UJI-DUPLIKAT", mac_address="02:00:00:00:00:01")
                )
            raise AssertionError("MAC duplikat diterima")
        except IntegrityError:
            pass
        assert (await req("GET", "/api/v1/devices"))["total"] == 1
        with test_engine.begin() as connection:
            register_device(
                connection, DeviceWrite(id="UJI-NODE-2", mac_address="02:00:00:00:00:02")
            )
        try:
            DeviceWrite(id="INVALID ID", mac_address="salah")
            raise AssertionError("Identitas perangkat tidak valid diterima")
        except ValidationError:
            pass

        session = await req(
            "POST",
            "/api/v1/sessions",
            {
                "goat_id": gid,
                "device_id": "UJI-NODE-1",
                "start_time": "2026-11-12T08:00:00+08:00",
            },
            201,
        )
        sid = session["id"]
        assert session["start_time"] == "2026-11-12T00:00:00Z"
        await req(
            "POST",
            "/api/v1/sessions",
            {
                "goat_id": gid,
                "device_id": "UJI-NODE-2",
                "start_time": "2026-11-12T08:30:00+08:00",
            },
            409,
        )
        await req("PATCH", "/api/v1/devices/UJI-NODE-1", {"status": "Maintenance"}, 409)
        await req(
            "POST",
            f"/api/v1/sessions/{sid}/close",
            {"end_time": "2026-11-12T07:59:00+08:00"},
            422,
        )
        assert (await req("GET", f"/api/v1/goats/{gid}"))["active_session"]["id"] == sid
        await req("DELETE", f"/api/v1/goats/{gid}", code=409)
        closed = await req(
            "POST", f"/api/v1/sessions/{sid}/close", {"end_time": "2026-11-12T09:00:00+08:00"}
        )
        assert closed["status"] == "Completed"
        await req(
            "POST",
            f"/api/v1/sessions/{sid}/close",
            {"end_time": "2026-11-12T10:00:00+08:00"},
            409,
        )
        assert (await req("GET", f"/api/v1/goats/{gid}"))["active_session"] is None
        await req(
            "POST",
            "/api/v1/sessions",
            {
                "goat_id": gid,
                "device_id": "UJI-NODE-1",
                "start_time": "2026-11-12T09:00:00+08:00",
                "end_time": "2026-11-12T10:00:00+08:00",
            },
            201,
        )
        assert (await req("GET", f"/api/v1/sessions?goat_id={gid}"))["total"] == 2

        note_data = {
            "goat_id": gid,
            "record_type": "Kondisi",
            "title": "Uji catatan",
            "description": "Hanya di schema pengujian",
            "event_time": "2026-11-14T08:00:00+08:00",
        }
        note = await req("POST", "/api/v1/care-logs", note_data, 201)
        nid = note["id"]
        assert note["user_id"] == 1 and note["event_time"] == "2026-11-14T00:00:00Z"
        note = await req(
            "PUT", f"/api/v1/care-logs/{nid}", {**note_data, "title": "Judul diubah"}
        )
        assert note["title"] == "Judul diubah"
        assert (await req("GET", f"/api/v1/care-logs?goat_id={gid}&record_type=Kondisi"))[
            "total"
        ] == 1
        other = await req(
            "POST", "/login/", {"email": "uji2@example.invalid", "password": password}
        )
        other_headers = {"Authorization": "Bearer " + other["access_token"]}
        await req("PUT", f"/api/v1/care-logs/{nid}", note_data, 403, other_headers)
        await req("DELETE", f"/api/v1/care-logs/{nid}", code=403, headers=other_headers)
        await req("DELETE", f"/api/v1/care-logs/{nid}", code=204)
        await req("GET", f"/api/v1/care-logs/{nid}", code=404)

        empty = await req("GET", f"/api/v1/activity-summary?goat_id={gid}&date=2026-11-14")
        assert (
            not empty["has_data"]
            and len(empty["activities"]) == 5
            and empty["valid_duration_seconds"] == 0
        )
        await req("GET", f"/api/v1/activity-summary?goat_id={gid}&date=salah", code=422)
        history = await req(
            "POST",
            "/api/v1/sessions",
            {
                "goat_id": gid,
                "device_id": "UJI-NODE-1",
                "start_time": "2026-11-13T15:59:50Z",
                "end_time": "2026-11-14T16:00:10Z",
            },
            201,
        )
        with test_engine.begin() as c:
            result = c.execute(
                text(
                    "INSERT INTO sensor_files(session_id,device_id,boot_id,file_sequence,file_name,file_path,processing_status) VALUES(:sid,'UJI-NODE-1','uji-boot',1,'uji.csv','/uji.csv','Processed')"
                ),
                {"sid": history["id"]},
            )
            fid = result.lastrowid
            values = [("Makan/Merumput", "2026-11-13 15:59:58", "2026-11-13 16:00:03")]
            values += [
                (label, f"2026-11-14 01:00:{i*5:02}", f"2026-11-14 01:00:{i*5+5:02}")
                for i, label in enumerate(["Berjalan", "Tidak Aktif", "Berlari", "Berkelahi"])
            ]
            for i, (label, start, end) in enumerate(values):
                c.execute(
                    text(
                        "INSERT INTO predictions(session_id,sensor_file_id,start_sample_index,end_sample_index,window_start_time,window_end_time,predicted_activity,model_version,created_at) VALUES(:sid,:fid,:first,:last,:start,:end,:label,'model-a','2026-11-14 02:00:00')"
                    ),
                    {
                        "sid": history["id"],
                        "fid": fid,
                        "first": i * 125 + 1,
                        "last": (i + 1) * 125,
                        "start": start,
                        "end": end,
                        "label": label,
                    },
                )
            c.execute(
                text(
                    "INSERT INTO predictions(session_id,sensor_file_id,start_sample_index,end_sample_index,window_start_time,window_end_time,predicted_activity,model_version,created_at) VALUES(:sid,:fid,1,125,'2026-11-14 03:00:00','2026-11-14 03:00:05','Berlari','model-b','2026-11-14 04:00:00')"
                ),
                {"sid": history["id"], "fid": fid},
            )
        summary = await req(
            "GET",
            f"/api/v1/activity-summary?goat_id={gid}&date=2026-11-14&model_version=model-a",
        )
        assert summary["has_data"] and summary["valid_duration_seconds"] == 23, summary
        assert summary["activities"][0]["duration_seconds"] == 3
        latest = await req("GET", f"/api/v1/activity-summary?goat_id={gid}&date=2026-11-14")
        assert latest["model_version"] == "model-b" and latest["valid_duration_seconds"] == 5
        assert (await req("GET", f"/api/v1/activity-summary?goat_id={gid}&date=2026-11-15"))[
            "has_data"
        ] is False

        with test_engine.begin() as c:
            c.execute(text("""
                UPDATE sensor_files SET processing_model_version='model-c',
                    recording_start_at='2026-11-14 01:00:00', recording_end_at='2026-11-14 04:30:00'
                WHERE id=:fid
            """), {"fid": fid})
        updated = await req("GET", f"/api/v1/activity-summary?goat_id={gid}&date=2026-11-14")
        assert updated["model_version"] == "model-c" and updated["valid_duration_seconds"] == 0
        assert not updated["has_data"] and len(updated["activities"]) == 5
        archived = await req(
            "GET", f"/api/v1/activity-summary?goat_id={gid}&date=2026-11-14&model_version=model-b",
        )
        assert archived["valid_duration_seconds"] == 5 and archived["has_data"]
        await req("DELETE", f"/api/v1/goats/{gid}", code=204)
        await req("DELETE", f"/api/v1/goats/{gid}", code=204)
        assert (await req("GET", "/api/v1/goats"))["total"] == 0
        assert (await req("GET", f"/api/v1/goats/{gid}"))["goat_id"] == gid
        assert (await req(
            "GET", f"/api/v1/activity-summary?goat_id={gid}&date=2026-11-14&model_version=model-b",
        ))["valid_duration_seconds"] == 5
        await req(
            "POST", "/api/v1/sessions",
            {"goat_id": gid, "device_id": "UJI-NODE-1", "start_time": "2026-11-15T00:00:00Z"},
            404,
        )
        second_login = await req(
            "POST", "/login/", {"email": "uji1@example.invalid", "password": password}
        )
        other_session = {"Authorization": "Bearer " + second_login["access_token"]}
        await req("POST", "/auth/logout", code=204)
        await req("POST", "/auth/logout", code=204)
        await req("GET", "/auth/me", code=401)
        assert (await req("GET", "/auth/me", headers=other_session))["id"] == logged["user"]["id"]


if __name__ == "__main__":
    before = counts()
    try:
        with engine.connect() as c:
            ddls = {t: c.execute(text("SHOW CREATE TABLE " + t)).one()[1] for t in TABLES}
            triggers = (
                c.execute(
                    text(
                        "SELECT TRIGGER_NAME,ACTION_TIMING,EVENT_MANIPULATION,EVENT_OBJECT_TABLE,ACTION_STATEMENT FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE()"
                    )
                )
                .mappings()
                .all()
            )
            c.execute(text("CREATE DATABASE `" + schema + "` CHARACTER SET utf8mb4"))
        with test_engine.connect() as c:
            for t in TABLES:
                c.execute(text(ddls[t]))
            for tr in triggers:
                c.execute(
                    text(
                        f"CREATE TRIGGER `{tr['TRIGGER_NAME']}` {tr['ACTION_TIMING']} {tr['EVENT_MANIPULATION']} ON `{tr['EVENT_OBJECT_TABLE']}` FOR EACH ROW {tr['ACTION_STATEMENT']}"
                    )
                )
            c.commit()
        with test_engine.begin() as c:
            for i in (1, 2):
                c.execute(
                    text(
                        "INSERT INTO users(id,name,email,password_hash) VALUES(:id,:name,:email,:hash)"
                    ),
                    {
                        "id": i,
                        "name": f"Penguji {i}",
                        "email": f"uji{i}@example.invalid",
                        "hash": password_hasher.hash(password),
                    },
                )
        main.app.dependency_overrides[get_connection] = test_connection
        asyncio.run(run())
        assert counts() == before, "Jumlah baris database aplikasi berubah."
        path = Path(__file__).resolve().parents[1] / "logs" / "verifikasi_fitur.json"
        path.write_text(
            json.dumps(
                {
                    "passed": True,
                    "temporary_schema": schema,
                    "application_row_counts_unchanged": True,
                    "checks": [
                        "CRUD kambing",
                        "registrasi perangkat oleh tim",
                        "API peternak tidak menerima registrasi perangkat",
                        "credential tidak bocor",
                        "konflik MAC",
                        "penggunaan collar dan konflik waktu",
                        "batas waktu berdampingan",
                        "penutupan collar",
                        "CRUD catatan dan hak pembuat",
                        "filter catatan",
                        "ringkasan lima aktivitas",
                        "batas hari WITA",
                        "pemisahan versi model",
                        "kondisi tanpa prediksi",
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            "Seluruh pengujian API fitur: LULUS. Database aplikasi tidak diisi data uji.",
            flush=True,
        )
    finally:
        main.app.dependency_overrides.clear()
        test_engine.dispose()
        assert re.fullmatch(r"goattrack_test_[0-9a-f]{12}", schema)
        with engine.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS `" + schema + "`"))
        engine.dispose()
