"""Tambah satu pengguna melalui terminal; kata sandi diketik tersembunyi."""

from getpass import getpass

from sqlalchemy import text

from auth import password_hasher
from database import engine


def main():
    name = input("Nama pengguna: ").strip()
    email = input("Email: ").strip()
    password = getpass("Kata sandi baru (minimal 8 karakter): ")
    confirmation = getpass("Ulangi kata sandi: ")
    if not name or len(name) > 100 or "@" not in email or len(email) > 255:
        raise SystemExit("Nama atau email belum sesuai.")
    if len(password) < 8 or len(password) > 1024 or password != confirmation:
        raise SystemExit("Panjang atau konfirmasi kata sandi belum sesuai.")
    try:
        with engine.begin() as connection:
            exists = connection.execute(
                text("SELECT id FROM users WHERE email = :email"),
                {"email": email},
            ).first()
            if exists:
                raise SystemExit("Email sudah terdaftar; akun lama tidak diubah.")
            result = connection.execute(
                text(
                    "INSERT INTO users (name, email, password_hash) "
                    "VALUES (:name, :email, :password_hash)"
                ),
                {
                    "name": name,
                    "email": email,
                    "password_hash": password_hasher.hash(password),
                },
            )
            user_id = result.lastrowid
        print(f"Pengguna tersimpan dengan ID {user_id}. Kata sandi disimpan sebagai hash.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
