"""Dijalankan tim pada laptop backend saat menyiapkan collar, bukan oleh peternak."""

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from database import engine
from device_registration import register_device
from feature_schemas import DeviceWrite


def main():
    try:
        print("Pendaftaran collar oleh tim GoatTrack")
        print("Isi ID firmware dan MAC Wi-Fi ESP32 yang sebenarnya.")
        try:
            body = DeviceWrite(
                id=input("ID collar: ").strip(),
                mac_address=input("MAC Wi-Fi ESP32: ").strip(),
            )
        except ValidationError:
            raise SystemExit(
                "Isian belum sesuai. ID maksimal 32 karakter (huruf, angka, . _ -). "
                "MAC harus berupa enam pasangan heksadesimal dipisahkan titik dua."
            ) from None

        try:
            with engine.begin() as connection:
                device = register_device(connection, body)
        except IntegrityError:
            raise SystemExit(
                "ID atau MAC sudah terdaftar. Perangkat lama tidak ditimpa."
            ) from None
        except SQLAlchemyError:
            raise SystemExit(
                "Database belum dapat diakses. Periksa MySQL dan .env backend."
            ) from None

        print(f"Collar {device.id} berhasil didaftarkan.")
        print("Simpan kode akses berikut untuk pengaturan collar oleh tim:")
        print(device.credential)
        print("Kode hanya ditampilkan kali ini. Jangan dibagikan kepada pengguna aplikasi.")
        print("Peternak cukup memperbarui daftar collar dan memilih kambing pemakainya.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
