CREATE DATABASE IF NOT EXISTS koperasi_sekolah CHARACTER SET utf8mb4;
USE koperasi_sekolah;

CREATE TABLE users (
  id_user       INT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(30) NOT NULL UNIQUE,
  password_hash CHAR(64)    NOT NULL,
  role          VARCHAR(20) NOT NULL DEFAULT 'admin'
);

CREATE TABLE anggota (
  id_anggota INT AUTO_INCREMENT PRIMARY KEY,
  no_anggota VARCHAR(20)  NOT NULL UNIQUE,
  nama       VARCHAR(100) NOT NULL,
  kelas      VARCHAR(20)  NOT NULL,
  no_hp      VARCHAR(15),
  alamat     VARCHAR(200),
  tgl_daftar TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE produk (
  id_produk   INT AUTO_INCREMENT PRIMARY KEY,
  kode        VARCHAR(20)  NOT NULL UNIQUE,
  nama_produk VARCHAR(100) NOT NULL,
  kategori    VARCHAR(50)  NOT NULL,
  harga_beli  INT NOT NULL CHECK (harga_beli >= 0),
  harga_jual  INT NOT NULL CHECK (harga_jual >= 0),
  stok        INT NOT NULL DEFAULT 0 CHECK (stok >= 0)
);

CREATE TABLE penjualan (
  id_penjualan INT AUTO_INCREMENT PRIMARY KEY,
  no_nota      VARCHAR(25) NOT NULL UNIQUE,
  tanggal      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  id_anggota   INT NULL,
  id_produk    INT NOT NULL,
  jumlah       INT NOT NULL,
  harga_satuan INT NOT NULL,
  total        INT NOT NULL,
  FOREIGN KEY (id_anggota) REFERENCES anggota(id_anggota) ON DELETE RESTRICT ON UPDATE CASCADE,
  FOREIGN KEY (id_produk)  REFERENCES produk(id_produk)   ON DELETE RESTRICT ON UPDATE CASCADE
);

CREATE TABLE simpanan (
  id_simpanan INT AUTO_INCREMENT PRIMARY KEY,
  id_anggota  INT NOT NULL,
  jenis       ENUM('Pokok','Wajib','Sukarela') NOT NULL,
  tipe        ENUM('Setor','Tarik') NOT NULL,
  jumlah      INT NOT NULL,
  tanggal     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  keterangan  VARCHAR(150),
  FOREIGN KEY (id_anggota) REFERENCES anggota(id_anggota) ON DELETE RESTRICT ON UPDATE CASCADE
);

CREATE TABLE transaksi (
  id_transaksi INT AUTO_INCREMENT PRIMARY KEY,
  tanggal      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  jenis        ENUM('Pemasukan','Pengeluaran') NOT NULL,
  kategori     VARCHAR(50) NOT NULL,
  jumlah       INT NOT NULL,
  keterangan   VARCHAR(200)
);

-- Data contoh (login: admin / admin123)
INSERT INTO users (username, password_hash, role) VALUES ('admin', SHA2('admin123', 256), 'admin');

INSERT INTO anggota (no_anggota, nama, kelas, no_hp, alamat) VALUES
('A001', 'Budi Santoso', 'X IPA 1',  '081234567890', 'Jl. Melati No. 5'),
('A002', 'Siti Aminah',  'XI IPS 2', '081298765432', 'Jl. Mawar No. 12');

INSERT INTO produk (kode, nama_produk, kategori, harga_beli, harga_jual, stok) VALUES
('P001', 'Buku Tulis 38 Lembar', 'ATK',     2500, 3500, 50),
('P002', 'Pulpen Standard',      'ATK',     1500, 2500, 100),
('P003', 'Air Mineral 600ml',    'Minuman', 2000, 3000, 40),
('P004', 'Roti Coklat',          'Makanan', 3000, 4500, 30);