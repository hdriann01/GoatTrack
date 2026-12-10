"""Daftarkan router fitur pada satu prefix versi API."""

from fastapi import APIRouter

from . import activities, devices, goats, notes, sensor_files, sessions

router = APIRouter(prefix="/api/v1")
for module in (goats, devices, sessions, notes, activities, sensor_files):
    router.include_router(module.router)