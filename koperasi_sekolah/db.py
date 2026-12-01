"""db.py - koneksi dan helper query MySQL (XAMPP)."""
import mysql.connector

CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",              # default XAMPP: kosong
    "database": "koperasi_sekolah",
}


def get_connection():
    return mysql.connector.connect(**CONFIG)


def query(sql, params=(), fetch=True):
    """Jalankan satu query. Selalu pakai parameter (%s) agar aman dari SQL Injection."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or None)
        if fetch:
            return cur.fetchall()
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def run_atomic(operasi):
    """Jalankan beberapa query sekaligus; jika satu gagal, semuanya dibatalkan (rollback).
    operasi = [(sql, params, harus_berubah), ...]"""
    conn = get_connection()
    try:
        cur = conn.cursor()
        for sql, params, harus_berubah in operasi:
            cur.execute(sql, params)
            if harus_berubah and cur.rowcount == 0:
                raise ValueError("Operasi gagal: stok tidak mencukupi atau data tidak ditemukan.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":      # tes koneksi: python db.py
    try:
        conn = get_connection()
        print("Koneksi berhasil ke database:", CONFIG["database"])
        conn.close()
    except Exception as e:
        print("Koneksi GAGAL:", e)
        print("Pastikan MySQL di XAMPP sudah Start dan database.sql sudah diimpor.")