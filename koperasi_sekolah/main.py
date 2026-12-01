"""main.py - Manajemen Koperasi Sekolah (Tkinter + ttkbootstrap + MySQL)."""
import csv
import functools
import hashlib
import re
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, messagebox

import ttkbootstrap as ttk
from mysql.connector import Error, IntegrityError
from ttkbootstrap.constants import *

import db


# ==================== HELPER UMUM ====================
def rupiah(n):
    return "Rp {:,}".format(int(n or 0)).replace(",", ".")


def fmt(dt):
    return dt.strftime("%d-%m-%Y %H:%M")


def aman(fungsi):
    """Dekorator: tangkap error validasi & database agar aplikasi tidak crash."""
    @functools.wraps(fungsi)
    def pembungkus(*a, **k):
        try:
            return fungsi(*a, **k)
        except ValueError as e:
            messagebox.showwarning("Validasi", str(e))
        except IntegrityError as e:
            messagebox.showerror("Data Tidak Valid",
                                 "Data duplikat atau masih dipakai data lain.\n" + str(e.msg))
        except Error as e:
            messagebox.showerror("Kesalahan Database",
                                 f"{e}\n\nPastikan MySQL di XAMPP sudah Start.")
    return pembungkus

def judul_halaman(master, teks, sub=""):
    kepala = ttk.Frame(master)
    kepala.pack(fill=X, pady=(0, 6))
    ttk.Label(kepala, text=teks, font=("Segoe UI", 22, "bold"), bootstyle=PRIMARY).pack(anchor=W)
    if sub:
        ttk.Label(kepala, text=sub, bootstyle=SECONDARY).pack(anchor=W)

def buat_tabel(parent, kolom, tinggi=12):
    """kolom = [(id, judul, lebar), ...] -> (frame, treeview)"""
    wadah = ttk.Frame(parent)
    tree = ttk.Treeview(wadah, columns=[k[0] for k in kolom], show="headings",
                        height=tinggi, bootstyle="success")
    for id_, judul, lebar in kolom:
        tree.heading(id_, text=judul)
        tree.column(id_, width=lebar, anchor=W)
    sb = ttk.Scrollbar(wadah, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side=LEFT, fill=BOTH, expand=YES)
    sb.pack(side=RIGHT, fill=Y)
    return wadah, tree


def isi_tabel(tree, baris):
    tree.delete(*tree.get_children())
    warna = ttk.Style().colors
    tree.tag_configure("ganjil", background=warna.inputbg)
    for n, b in enumerate(baris):
        tree.insert("", END, values=b, tags=("ganjil" if n % 2 else "genap",))


def saldo_simpanan(id_anggota, jenis=None):
    sql = ("SELECT COALESCE(SUM(CASE WHEN tipe='Setor' THEN jumlah ELSE -jumlah END),0) "
           "FROM simpanan WHERE id_anggota=%s")
    params = [id_anggota]
    if jenis:
        sql += " AND jenis=%s"
        params.append(jenis)
    return int(db.query(sql, tuple(params))[0][0])


def angka_positif(teks, nama="Jumlah"):
    teks = teks.strip()
    if not teks.isdigit() or int(teks) <= 0:
        raise ValueError(f"{nama} harus berupa angka bulat lebih dari 0.")
    return int(teks)


# ==================== FRAME CRUD UMUM (Anggota & Stok Barang) ====================
class CrudFrame(ttk.Frame):
    """fields = [(kolom_db, label, tipe, wajib)]; tipe: text | int | hp"""

    def __init__(self, master, judul, tabel, pk, fields, cari_kolom, urut):
        super().__init__(master, padding=15)
        self.tabel, self.pk, self.fields = tabel, pk, fields
        self.cari_kolom, self.urut = cari_kolom, urut
        self.id_terpilih = None

        judul_halaman(self, judul)
        form = ttk.Labelframe(self, text="Form Data", padding=12)
        form.pack(fill=X, pady=10)

        self.entries = {}
        for i, (kol, label, tipe, wajib) in enumerate(fields):
            baris, kolom = divmod(i, 3)
            ttk.Label(form, text=label + (" *" if wajib else "")).grid(
                row=baris * 2, column=kolom, sticky=W, padx=6)
            e = ttk.Entry(form, width=28)
            e.grid(row=baris * 2 + 1, column=kolom, sticky=W, padx=6, pady=(0, 8))
            self.entries[kol] = e

        tombol = ttk.Frame(form)
        tombol.grid(row=20, column=0, columnspan=3, sticky=W, pady=4)
        ttk.Button(tombol, text="Tambah", bootstyle=SUCCESS, command=self.tambah).pack(side=LEFT, padx=4)
        ttk.Button(tombol, text="Ubah", bootstyle=WARNING, command=self.ubah).pack(side=LEFT, padx=4)
        ttk.Button(tombol, text="Hapus", bootstyle=DANGER, command=self.hapus).pack(side=LEFT, padx=4)
        ttk.Button(tombol, text="Bersihkan", bootstyle=SECONDARY, command=self.bersih).pack(side=LEFT, padx=4)

        cari = ttk.Frame(self)
        cari.pack(fill=X)
        ttk.Label(cari, text="🔍 Cari:").pack(side=LEFT)
        self.var_cari = tk.StringVar()
        self.var_cari.trace_add("write", lambda *_: self.muat())
        ttk.Entry(cari, textvariable=self.var_cari, width=30).pack(side=LEFT, padx=6)

        kolom_tabel = [(pk, "ID", 50)] + [(k, l, 130) for k, l, _, _ in fields]
        wadah, self.tree = buat_tabel(self, kolom_tabel)
        wadah.pack(fill=BOTH, expand=YES, pady=8)
        self.tree.bind("<<TreeviewSelect>>", self.pilih)
        self.muat()

    @aman
    def muat(self):
        kolom = ", ".join([self.pk] + [f[0] for f in self.fields])
        sql, params = f"SELECT {kolom} FROM {self.tabel}", ()
        kata = self.var_cari.get().strip()
        if kata:
            sql += " WHERE " + " OR ".join(f"{k} LIKE %s" for k in self.cari_kolom)
            params = tuple(f"%{kata}%" for _ in self.cari_kolom)
        sql += f" ORDER BY {self.urut}"
        isi_tabel(self.tree, db.query(sql, params))

    def ambil_data(self):
        """Validasi input form, kembalikan dict {kolom: nilai}."""
        data = {}
        for kol, label, tipe, wajib in self.fields:
            nilai = self.entries[kol].get().strip()
            if wajib and not nilai:
                raise ValueError(f"{label} wajib diisi.")
            if tipe == "int":
                if not nilai.isdigit():
                    raise ValueError(f"{label} harus berupa angka bulat (0 atau lebih).")
                nilai = int(nilai)
            elif tipe == "hp" and nilai and not re.fullmatch(r"0\d{9,13}", nilai):
                raise ValueError("No. HP harus diawali 0 dan terdiri dari 10-14 digit.")
            data[kol] = nilai
        return data

    @aman
    def tambah(self):
        d = self.ambil_data()
        kolom = ", ".join(d)
        marks = ", ".join(["%s"] * len(d))
        db.query(f"INSERT INTO {self.tabel} ({kolom}) VALUES ({marks})", tuple(d.values()), fetch=False)
        self.bersih()
        self.muat()
        messagebox.showinfo("Berhasil", "Data berhasil ditambahkan.")

    @aman
    def ubah(self):
        if self.id_terpilih is None:
            raise ValueError("Pilih data pada tabel terlebih dahulu.")
        d = self.ambil_data()
        set_ = ", ".join(f"{k}=%s" for k in d)
        db.query(f"UPDATE {self.tabel} SET {set_} WHERE {self.pk}=%s",
                 tuple(d.values()) + (self.id_terpilih,), fetch=False)
        self.bersih()
        self.muat()
        messagebox.showinfo("Berhasil", "Data berhasil diubah.")

    @aman
    def hapus(self):
        if self.id_terpilih is None:
            raise ValueError("Pilih data pada tabel terlebih dahulu.")
        if not messagebox.askyesno("Konfirmasi", "Yakin ingin menghapus data ini?"):
            return
        db.query(f"DELETE FROM {self.tabel} WHERE {self.pk}=%s", (self.id_terpilih,), fetch=False)
        self.bersih()
        self.muat()
        messagebox.showinfo("Berhasil", "Data berhasil dihapus.")

    def pilih(self, _event=None):
        terpilih = self.tree.selection()
        if not terpilih:
            return
        nilai = self.tree.item(terpilih[0], "values")
        self.id_terpilih = nilai[0]
        for (kol, *_sisa), v in zip(self.fields, nilai[1:]):
            self.entries[kol].delete(0, END)
            self.entries[kol].insert(0, v)

    def bersih(self):
        self.id_terpilih = None
        for e in self.entries.values():
            e.delete(0, END)
        self.tree.selection_remove(*self.tree.selection())


class AnggotaFrame(CrudFrame):
    def __init__(self, master):
        super().__init__(
            master, "Data Anggota Koperasi", "anggota", "id_anggota",
            [("no_anggota", "No. Anggota", "text", True),
             ("nama", "Nama Lengkap", "text", True),
             ("kelas", "Kelas", "text", True),
             ("no_hp", "No. HP", "hp", False),
             ("alamat", "Alamat", "text", False)],
            ["no_anggota", "nama", "kelas"], "no_anggota")


class ProdukFrame(CrudFrame):
    def __init__(self, master):
        super().__init__(
            master, "Pengelolaan Stok Barang", "produk", "id_produk",
            [("kode", "Kode Barang", "text", True),
             ("nama_produk", "Nama Barang", "text", True),
             ("kategori", "Kategori", "text", True),
             ("harga_beli", "Harga Beli (Rp)", "int", True),
             ("harga_jual", "Harga Jual (Rp)", "int", True),
             ("stok", "Stok", "int", True)],
            ["kode", "nama_produk", "kategori"], "nama_produk")

    def ambil_data(self):
        d = super().ambil_data()
        if d["harga_jual"] < d["harga_beli"]:
            raise ValueError("Harga jual tidak boleh lebih kecil dari harga beli.")
        return d


# ==================== PENJUALAN ====================
class PenjualanFrame(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=15)
        self.produk, self.anggota = [], []
        judul_halaman(self, "Transaksi Penjualan")

        form = ttk.Labelframe(self, text="Transaksi Baru", padding=12)
        form.pack(fill=X, pady=10)
        ttk.Label(form, text="Barang *").grid(row=0, column=0, sticky=W, padx=6)
        self.cb_produk = ttk.Combobox(form, width=42, state="readonly")
        self.cb_produk.grid(row=1, column=0, padx=6, pady=(0, 8))
        self.cb_produk.bind("<<ComboboxSelected>>", self.hitung)

        ttk.Label(form, text="Pembeli").grid(row=0, column=1, sticky=W, padx=6)
        self.cb_anggota = ttk.Combobox(form, width=30, state="readonly")
        self.cb_anggota.grid(row=1, column=1, padx=6, pady=(0, 8))

        ttk.Label(form, text="Jumlah *").grid(row=0, column=2, sticky=W, padx=6)
        self.ent_jumlah = ttk.Entry(form, width=10)
        self.ent_jumlah.grid(row=1, column=2, padx=6, pady=(0, 8), sticky=W)
        self.ent_jumlah.bind("<KeyRelease>", self.hitung)

        self.lbl_total = ttk.Label(form, text="Total: Rp 0", font=("Segoe UI", 13, "bold"), bootstyle=SUCCESS)
        self.lbl_total.grid(row=2, column=0, sticky=W, padx=6, pady=4)
        ttk.Button(form, text="💾 Simpan Transaksi", bootstyle=SUCCESS, command=self.simpan).grid(
            row=2, column=1, sticky=W, padx=6)

        wadah, self.tree = buat_tabel(self, [
            ("nota", "No. Nota", 160), ("tgl", "Tanggal", 130), ("pembeli", "Pembeli", 150),
            ("barang", "Barang", 200), ("jml", "Jumlah", 70), ("total", "Total", 110)])
        ttk.Label(self, text="Riwayat Penjualan (100 terakhir)", font=("Segoe UI", 11, "bold")).pack(anchor=W)
        wadah.pack(fill=BOTH, expand=YES, pady=6)
        self.muat_pilihan()
        self.muat_riwayat()

    @aman
    def muat_pilihan(self):
        self.produk = db.query("SELECT id_produk, kode, nama_produk, harga_jual, stok "
                               "FROM produk WHERE stok > 0 ORDER BY nama_produk")
        self.cb_produk["values"] = [f"{p[1]} - {p[2]} | {rupiah(p[3])} | stok {p[4]}" for p in self.produk]
        self.anggota = db.query("SELECT id_anggota, no_anggota, nama FROM anggota ORDER BY nama")
        self.cb_anggota["values"] = ["Umum (bukan anggota)"] + [f"{a[1]} - {a[2]}" for a in self.anggota]
        self.cb_anggota.current(0)

    @aman
    def muat_riwayat(self):
        baris = db.query(
            "SELECT p.no_nota, p.tanggal, COALESCE(a.nama,'Umum'), pr.nama_produk, p.jumlah, p.total "
            "FROM penjualan p JOIN produk pr ON pr.id_produk = p.id_produk "
            "LEFT JOIN anggota a ON a.id_anggota = p.id_anggota "
            "ORDER BY p.id_penjualan DESC LIMIT 100")
        isi_tabel(self.tree, [(b[0], fmt(b[1]), b[2], b[3], b[4], rupiah(b[5])) for b in baris])

    def hitung(self, _event=None):
        i, j = self.cb_produk.current(), self.ent_jumlah.get().strip()
        total = self.produk[i][3] * int(j) if i >= 0 and j.isdigit() else 0
        self.lbl_total.config(text=f"Total: {rupiah(total)}")

    @aman
    def simpan(self):
        i = self.cb_produk.current()
        if i < 0:
            raise ValueError("Pilih barang terlebih dahulu.")
        jumlah = angka_positif(self.ent_jumlah.get())
        id_produk, kode, nama, harga, stok = self.produk[i]
        if jumlah > stok:
            raise ValueError(f"Stok tidak mencukupi. Stok tersedia: {stok}.")

        k = self.cb_anggota.current()
        id_anggota = self.anggota[k - 1][0] if k > 0 else None
        total = harga * jumlah
        nota = "NJ" + datetime.now().strftime("%Y%m%d%H%M%S")

        db.run_atomic([
            ("UPDATE produk SET stok = stok - %s WHERE id_produk=%s AND stok >= %s",
             (jumlah, id_produk, jumlah), True),
            ("INSERT INTO penjualan (no_nota, id_anggota, id_produk, jumlah, harga_satuan, total) "
             "VALUES (%s,%s,%s,%s,%s,%s)", (nota, id_anggota, id_produk, jumlah, harga, total), False),
            ("INSERT INTO transaksi (jenis, kategori, jumlah, keterangan) VALUES ('Pemasukan','Penjualan',%s,%s)",
             (total, f"Nota {nota} - {nama} x{jumlah}"), False),
        ])
        messagebox.showinfo("Berhasil", f"Penjualan tersimpan.\nNota  : {nota}\nTotal : {rupiah(total)}")
        self.ent_jumlah.delete(0, END)
        self.cb_produk.set("")
        self.hitung()
        self.muat_pilihan()
        self.muat_riwayat()


# ==================== SIMPANAN ====================
class SimpananFrame(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=15)
        self.anggota = []
        judul_halaman(self, "Simpanan Anggota")

        form = ttk.Labelframe(self, text="Transaksi Simpanan", padding=12)
        form.pack(fill=X, pady=10)
        for kol, teks in enumerate(["Anggota *", "Jenis *", "Tipe *", "Jumlah (Rp) *", "Keterangan"]):
            ttk.Label(form, text=teks).grid(row=0, column=kol, sticky=W, padx=6)

        self.cb_anggota = ttk.Combobox(form, width=30, state="readonly")
        self.cb_anggota.grid(row=1, column=0, padx=6, pady=(0, 8))
        self.cb_anggota.bind("<<ComboboxSelected>>", self.tampil_saldo)
        self.cb_jenis = ttk.Combobox(form, width=12, state="readonly", values=["Pokok", "Wajib", "Sukarela"])
        self.cb_jenis.grid(row=1, column=1, padx=6, pady=(0, 8))
        self.cb_jenis.current(0)
        self.cb_tipe = ttk.Combobox(form, width=10, state="readonly", values=["Setor", "Tarik"])
        self.cb_tipe.grid(row=1, column=2, padx=6, pady=(0, 8))
        self.cb_tipe.current(0)
        self.ent_jumlah = ttk.Entry(form, width=16)
        self.ent_jumlah.grid(row=1, column=3, padx=6, pady=(0, 8))
        self.ent_ket = ttk.Entry(form, width=28)
        self.ent_ket.grid(row=1, column=4, padx=6, pady=(0, 8))

        self.lbl_saldo = ttk.Label(form, text="Pilih anggota untuk melihat saldo simpanan.", bootstyle=INFO)
        self.lbl_saldo.grid(row=2, column=0, columnspan=4, sticky=W, padx=6)
        ttk.Button(form, text="💾 Simpan", bootstyle=SUCCESS, command=self.simpan).grid(row=2, column=4, sticky=E)

        ttk.Label(self, text="Riwayat Simpanan (100 terakhir)", font=("Segoe UI", 11, "bold")).pack(anchor=W)
        wadah, self.tree = buat_tabel(self, [
            ("id", "ID", 50), ("tgl", "Tanggal", 130), ("nama", "Anggota", 160), ("jenis", "Jenis", 80),
            ("tipe", "Tipe", 70), ("jml", "Jumlah", 110), ("ket", "Keterangan", 200)])
        wadah.pack(fill=BOTH, expand=YES, pady=6)
        self.muat()

    @aman
    def muat(self):
        self.anggota = db.query("SELECT id_anggota, no_anggota, nama FROM anggota ORDER BY nama")
        self.cb_anggota["values"] = [f"{a[1]} - {a[2]}" for a in self.anggota]
        baris = db.query(
            "SELECT s.id_simpanan, s.tanggal, a.nama, s.jenis, s.tipe, s.jumlah, s.keterangan "
            "FROM simpanan s JOIN anggota a ON a.id_anggota = s.id_anggota "
            "ORDER BY s.id_simpanan DESC LIMIT 100")
        isi_tabel(self.tree, [(b[0], fmt(b[1]), b[2], b[3], b[4], rupiah(b[5]), b[6] or "") for b in baris])

    @aman
    def tampil_saldo(self, _event=None):
        i = self.cb_anggota.current()
        if i < 0:
            return
        id_a = self.anggota[i][0]
        self.lbl_saldo.config(text=(
            f"Saldo  ➜  Pokok: {rupiah(saldo_simpanan(id_a, 'Pokok'))}  |  "
            f"Wajib: {rupiah(saldo_simpanan(id_a, 'Wajib'))}  |  "
            f"Sukarela: {rupiah(saldo_simpanan(id_a, 'Sukarela'))}  |  "
            f"Total: {rupiah(saldo_simpanan(id_a))}"))

    @aman
    def simpan(self):
        i = self.cb_anggota.current()
        if i < 0:
            raise ValueError("Pilih anggota terlebih dahulu.")
        jumlah = angka_positif(self.ent_jumlah.get())
        jenis, tipe, ket = self.cb_jenis.get(), self.cb_tipe.get(), self.ent_ket.get().strip()
        id_a, _no, nama = self.anggota[i]

        if tipe == "Tarik":
            if jenis == "Pokok":
                raise ValueError("Simpanan Pokok tidak dapat ditarik.")
            if jumlah > saldo_simpanan(id_a, jenis):
                raise ValueError(f"Saldo simpanan {jenis} tidak mencukupi.")

        db.run_atomic([
            ("INSERT INTO simpanan (id_anggota, jenis, tipe, jumlah, keterangan) VALUES (%s,%s,%s,%s,%s)",
             (id_a, jenis, tipe, jumlah, ket), False),
            ("INSERT INTO transaksi (jenis, kategori, jumlah, keterangan) VALUES (%s,%s,%s,%s)",
             ("Pemasukan" if tipe == "Setor" else "Pengeluaran", f"Simpanan {jenis}", jumlah,
              f"{tipe} simpanan {jenis} - {nama}"), False),
        ])
        messagebox.showinfo("Berhasil", "Transaksi simpanan berhasil disimpan.")
        self.ent_jumlah.delete(0, END)
        self.ent_ket.delete(0, END)
        self.muat()
        self.tampil_saldo()


# ==================== LAPORAN ====================
class LaporanFrame(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=15)
        judul_halaman(self, "Laporan Transaksi dan Keuangan")

        filt = ttk.Frame(self)
        filt.pack(fill=X, pady=8)
        ttk.Label(filt, text="Dari (YYYY-MM-DD):").pack(side=LEFT)
        self.ent_dari = ttk.Entry(filt, width=12)
        self.ent_dari.insert(0, date.today().replace(day=1).isoformat())
        self.ent_dari.pack(side=LEFT, padx=6)
        ttk.Label(filt, text="Sampai:").pack(side=LEFT)
        self.ent_sampai = ttk.Entry(filt, width=12)
        self.ent_sampai.insert(0, date.today().isoformat())
        self.ent_sampai.pack(side=LEFT, padx=6)
        ttk.Button(filt, text="Tampilkan", bootstyle=SUCCESS, command=self.muat).pack(side=LEFT, padx=4)
        ttk.Button(filt, text="Ekspor CSV", bootstyle="info-outline", command=self.ekspor).pack(side=LEFT, padx=4)

        self.lbl_ringkas = ttk.Label(self, font=("Segoe UI", 11, "bold"), bootstyle=SUCCESS)
        self.lbl_ringkas.pack(anchor=W, pady=4)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill=BOTH, expand=YES)
        tab1, tab2 = ttk.Frame(self.nb), ttk.Frame(self.nb)
        self.nb.add(tab1, text="Laporan Keuangan")
        self.nb.add(tab2, text="Laporan Penjualan")
        w1, self.tree_keu = buat_tabel(tab1, [
            ("id", "ID", 50), ("tgl", "Tanggal", 130), ("jenis", "Jenis", 100),
            ("kat", "Kategori", 130), ("jml", "Jumlah", 120), ("ket", "Keterangan", 330)], tinggi=9)
        w1.pack(fill=BOTH, expand=YES)
        w2, self.tree_jual = buat_tabel(tab2, [
            ("nota", "No. Nota", 150), ("tgl", "Tanggal", 120), ("pembeli", "Pembeli", 120),
            ("barang", "Barang", 160), ("jml", "Jml", 50), ("harga", "Harga", 90),
            ("total", "Total", 100), ("laba", "Laba", 90)], tinggi=9)
        w2.pack(fill=BOTH, expand=YES)

        # Catat pemasukan / pengeluaran lain (mis. beli stok barang, biaya listrik)
        lain = ttk.Labelframe(self, text="Catat Pemasukan / Pengeluaran Lain", padding=10)
        lain.pack(fill=X, pady=8)
        self.cb_jenis = ttk.Combobox(lain, width=12, state="readonly", values=["Pemasukan", "Pengeluaran"])
        self.cb_jenis.current(1)
        self.cb_jenis.pack(side=LEFT, padx=4)
        self.ent_kat = ttk.Entry(lain, width=16)
        self.ent_kat.pack(side=LEFT, padx=4)
        self.ent_jml = ttk.Entry(lain, width=12)
        self.ent_jml.pack(side=LEFT, padx=4)
        self.ent_ket = ttk.Entry(lain, width=30)
        self.ent_ket.pack(side=LEFT, padx=4)
        ttk.Button(lain, text="Catat", bootstyle=SUCCESS, command=self.catat).pack(side=LEFT, padx=4)
        ttk.Label(lain, text="(jenis | kategori | jumlah | keterangan)", bootstyle=SECONDARY).pack(side=LEFT)
        self.muat()

    def rentang(self):
        try:
            d = datetime.strptime(self.ent_dari.get().strip(), "%Y-%m-%d")
            s = datetime.strptime(self.ent_sampai.get().strip(), "%Y-%m-%d")
        except ValueError:
            raise ValueError("Format tanggal harus YYYY-MM-DD, contoh: 2026-12-01.")
        if d > s:
            raise ValueError("Tanggal awal tidak boleh melebihi tanggal akhir.")
        return d.strftime("%Y-%m-%d 00:00:00"), s.strftime("%Y-%m-%d 23:59:59")

    @aman
    def muat(self):
        dari, sampai = self.rentang()
        keu = db.query("SELECT id_transaksi, tanggal, jenis, kategori, jumlah, keterangan FROM transaksi "
                       "WHERE tanggal BETWEEN %s AND %s ORDER BY tanggal", (dari, sampai))
        jual = db.query(
            "SELECT p.no_nota, p.tanggal, COALESCE(a.nama,'Umum'), pr.nama_produk, p.jumlah, "
            "p.harga_satuan, p.total, (p.harga_satuan - pr.harga_beli) * p.jumlah "
            "FROM penjualan p JOIN produk pr ON pr.id_produk = p.id_produk "
            "LEFT JOIN anggota a ON a.id_anggota = p.id_anggota "
            "WHERE p.tanggal BETWEEN %s AND %s ORDER BY p.tanggal", (dari, sampai))

        isi_tabel(self.tree_keu, [(r[0], fmt(r[1]), r[2], r[3], rupiah(r[4]), r[5] or "") for r in keu])
        isi_tabel(self.tree_jual, [(r[0], fmt(r[1]), r[2], r[3], r[4], rupiah(r[5]), rupiah(r[6]), rupiah(r[7]))
                                   for r in jual])

        masuk = sum(int(r[4]) for r in keu if r[2] == "Pemasukan")
        keluar = sum(int(r[4]) for r in keu if r[2] == "Pengeluaran")
        total_jual = sum(int(r[6]) for r in jual)
        laba = sum(int(r[7]) for r in jual)
        self.lbl_ringkas.config(text=(
            f"Pemasukan: {rupiah(masuk)}   |   Pengeluaran: {rupiah(keluar)}   |   "
            f"Saldo: {rupiah(masuk - keluar)}   |   Penjualan: {rupiah(total_jual)}   |   Laba Penjualan: {rupiah(laba)}"))

    @aman
    def catat(self):
        kat = self.ent_kat.get().strip()
        if not kat:
            raise ValueError("Kategori wajib diisi.")
        jumlah = angka_positif(self.ent_jml.get())
        db.query("INSERT INTO transaksi (jenis, kategori, jumlah, keterangan) VALUES (%s,%s,%s,%s)",
                 (self.cb_jenis.get(), kat, jumlah, self.ent_ket.get().strip()), fetch=False)
        for e in (self.ent_kat, self.ent_jml, self.ent_ket):
            e.delete(0, END)
        self.muat()
        messagebox.showinfo("Berhasil", "Transaksi berhasil dicatat.")

    def ekspor(self):
        tree = self.tree_keu if self.nb.index(self.nb.select()) == 0 else self.tree_jual
        nama_file = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("File CSV", "*.csv")])
        if not nama_file:
            return
        with open(nama_file, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow([tree.heading(c)["text"] for c in tree["columns"]])
            for iid in tree.get_children():
                w.writerow(tree.item(iid, "values"))
        messagebox.showinfo("Berhasil", f"Laporan diekspor ke:\n{nama_file}")


# ==================== DASHBOARD ====================
IKON_KARTU = ["👥", "📦", "💰", "🛒", "🏦"]
class DashboardFrame(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=20)
        judul_halaman(self, "Dashboard", "Ringkasan koperasi hari ini ✨")
        kartu = ttk.Frame(self)
        kartu.pack(fill=X, pady=14)
        for i, (judul, isi, warna) in enumerate(self.ambil() or []):
            k = ttk.Frame(kartu, padding=20, bootstyle=warna)
            k.grid(row=0, column=i, padx=8, sticky=NSEW)
            kartu.columnconfigure(i, weight=1, uniform="kartu")
            ttk.Label(k, text=IKON_KARTU[i], font=("Segoe UI", 28),
                      bootstyle=f"inverse-{warna}").pack(anchor=W)
            ttk.Label(k, text=isi, font=("Segoe UI", 18, "bold"),
                      bootstyle=f"inverse-{warna}").pack(anchor=W, pady=(6, 0))
            ttk.Label(k, text=judul, bootstyle=f"inverse-{warna}").pack(anchor=W)

        ttk.Label(self, text="⚠ Stok Menipis (5 atau kurang)", font=("Segoe UI", 12, "bold"),
                  bootstyle=DANGER).pack(anchor=W, pady=(10, 4))
        wadah, tree = buat_tabel(self, [("kode", "Kode", 100), ("nama", "Nama Barang", 280),
                                        ("kat", "Kategori", 140), ("stok", "Stok", 80)], tinggi=8)
        wadah.pack(fill=BOTH, expand=YES)
        self.isi_menipis(tree)
    @aman
    def ambil(self):
        q = lambda sql: db.query(sql)[0][0]
        return [
            ("Jumlah Anggota", q("SELECT COUNT(*) FROM anggota"), "primary"),
            ("Jenis Barang", q("SELECT COUNT(*) FROM produk"), "info"),
            ("Total Simpanan", rupiah(q("SELECT COALESCE(SUM(CASE WHEN tipe='Setor' THEN jumlah ELSE -jumlah END),0) "
                                        "FROM simpanan")), "warning"),
            ("Penjualan Hari Ini", rupiah(q("SELECT COALESCE(SUM(jumlah),0) FROM transaksi "
                                            "WHERE kategori='Penjualan' AND DATE(tanggal)=CURDATE()")), "success"),
            ("Saldo Kas", rupiah(q("SELECT COALESCE(SUM(CASE WHEN jenis='Pemasukan' THEN jumlah ELSE -jumlah END),0) "
                                   "FROM transaksi")), "danger"),
        ]

    @aman
    def isi_menipis(self, tree):
        isi_tabel(tree, db.query("SELECT kode, nama_produk, kategori, stok FROM produk "
                                 "WHERE stok <= 5 ORDER BY stok"))


# ==================== APLIKASI UTAMA ====================
MENU = [("Dashboard", "📊"), ("Anggota", "👥"), ("Stok Barang", "📦"),
        ("Penjualan", "🛒"), ("Simpanan", "💰"), ("Laporan", "📑")]
HALAMAN = {"Dashboard": DashboardFrame, "Anggota": AnggotaFrame, "Stok Barang": ProdukFrame,
           "Penjualan": PenjualanFrame, "Simpanan": SimpananFrame, "Laporan": LaporanFrame}


class App(ttk.Window):
    def __init__(self):
        super().__init__(title="Manajemen Koperasi Sekolah", themename="vapor", size=(1250, 720))
        self.minsize(1100, 650)

        # Gaya global: tabel dan tombol lebih lega dan modern
        gaya = ttk.Style()
        gaya.configure("Treeview", rowheight=34, font=("Segoe UI", 10))
        gaya.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), padding=8)
        gaya.configure("TButton", font=("Segoe UI", 10, "bold"), padding=(14, 8))

        self.tampil_login()

    def bersihkan(self):
        for w in self.winfo_children():
            w.destroy()

    # ---------- Login ----------
    def tampil_login(self):
        self.bersihkan()

        # Panel kiri berwarna
        kiri = ttk.Frame(self, bootstyle="primary")
        kiri.place(relx=0, rely=0, relwidth=0.5, relheight=1)
        isi_kiri = ttk.Frame(kiri, bootstyle="primary")
        isi_kiri.place(relx=0.5, rely=0.5, anchor=CENTER)
        ttk.Label(isi_kiri, text="🤝", font=("Segoe UI", 70), bootstyle="inverse-primary").pack()
        ttk.Label(isi_kiri, text="Koperasi Sekolah", font=("Segoe UI", 30, "bold"),
                  bootstyle="inverse-primary").pack(pady=(6, 0))
        ttk.Label(isi_kiri, text="Belanja, nabung, dan tumbuh bareng ✨", font=("Segoe UI", 13),
                  bootstyle="inverse-primary").pack(pady=8)

        # Panel kanan berisi form login
        kanan = ttk.Frame(self)
        kanan.place(relx=0.5, rely=0, relwidth=0.5, relheight=1)
        box = ttk.Frame(kanan)
        box.place(relx=0.5, rely=0.5, anchor=CENTER)
        ttk.Label(box, text="Hai, selamat datang! 👋", font=("Segoe UI", 22, "bold")).pack(anchor=W)
        ttk.Label(box, text="Masuk dulu yuk untuk mulai kelola koperasi",
                  bootstyle=SECONDARY).pack(anchor=W, pady=(0, 22))
        ttk.Label(box, text="Username").pack(anchor=W)
        self.ent_user = ttk.Entry(box, width=36)
        self.ent_user.pack(pady=(2, 12))
        ttk.Label(box, text="Password").pack(anchor=W)
        self.ent_pass = ttk.Entry(box, width=36, show="•")
        self.ent_pass.pack(pady=(2, 0))
        ttk.Button(box, text="Masuk  →", bootstyle=PRIMARY, width=34, command=self.login).pack(pady=18)
        ttk.Label(box, text="Default: admin / admin123", bootstyle=SECONDARY).pack()
        self.ent_user.focus()
        self.bind("<Return>", lambda _e: self.login())

    @aman
    def login(self):
        user, pw = self.ent_user.get().strip(), self.ent_pass.get()
        if not user or not pw:
            raise ValueError("Username dan password wajib diisi.")
        hasil = db.query("SELECT username FROM users WHERE username=%s AND password_hash=%s",
                         (user, hashlib.sha256(pw.encode()).hexdigest()))
        if not hasil:
            raise ValueError("Username atau password salah.")
        self.user = user
        self.unbind("<Return>")
        self.tampil_utama()

    # ---------- Tampilan utama ----------
    def tampil_utama(self):
        self.bersihkan()
        side = ttk.Frame(self, bootstyle="primary", padding=(14, 22))
        side.pack(side=LEFT, fill=Y)
        ttk.Label(side, text="🤝", font=("Segoe UI", 38), bootstyle="inverse-primary").pack()
        ttk.Label(side, text="Koperasi Sekolah", font=("Segoe UI", 15, "bold"),
                  bootstyle="inverse-primary").pack()
        ttk.Label(side, text=f"Hai, {self.user} 👋", bootstyle="inverse-primary").pack(pady=(2, 26))

        self.tombol_menu = {}
        for nama, ikon in MENU:
            b = ttk.Button(side, text=f"{ikon}   {nama}", width=20, bootstyle="primary",
                           command=lambda n=nama: self.buka(n))
            b.pack(pady=4)
            self.tombol_menu[nama] = b
        ttk.Button(side, text="⏻   Keluar", width=20, bootstyle="danger",
                   command=self.tampil_login).pack(side=BOTTOM, pady=6)

        self.isi = ttk.Frame(self)
        self.isi.pack(side=RIGHT, fill=BOTH, expand=YES)
        self.buka("Dashboard")

    def buka(self, nama):
        for w in self.isi.winfo_children():
            w.destroy()
        HALAMAN[nama](self.isi).pack(fill=BOTH, expand=YES)
        for n, b in self.tombol_menu.items():
            b.configure(bootstyle="light" if n == nama else "primary")

if __name__ == "__main__":
    App().mainloop()