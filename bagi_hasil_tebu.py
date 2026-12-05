import csv
from datetime import datetime


def format_rp(nominal: float) -> str:
    """Format angka ke format Rupiah Indonesia."""
    negatif = nominal < 0
    angka = abs(round(nominal))
    terformat = f"{angka:,}".replace(",", ".")
    return f"-Rp {terformat}" if negatif else f"Rp {terformat}"


def baca_float(pesan: str, boleh_kosong: bool = False, default: float = 0.0) -> float:
    """Baca input angka desimal/bulat dengan aman (mendukung koma atau titik)."""
    while True:
        teks = input(pesan).strip()
        if teks == "" and boleh_kosong:
            return default
        teks_bersih = teks.replace(".", "").replace(",", ".") if ("." in teks and "," in teks) else teks.replace(",", ".")
        try:
            return float(teks_bersih)
        except ValueError:
            print("  [!] Masukkan angka yang valid (contoh: 25000000 atau 2.5).")


def baca_teks(pesan: str, default: str = "") -> str:
    teks = input(pesan).strip()
    return teks if teks else default


def hitung_bagi_hasil(data: dict) -> dict:
    luas_ha = data["luas_ha"]
    pendapatan_kotor = data["pendapatan_kotor"]
    modal = data["modal"]
    persen_per_ha = data["persen_per_ha"]
    biaya_lain = data["biaya_lain"]
    porsi_mitra_sisa = data["porsi_mitra_sisa"]

    # Skema: 10% per hektare dari pendapatan kotor (bisa disesuaikan dengan kontrak)
    # Contoh: luas 2 ha dengan 10%/ha -> 2 * 10% = 20% dari pendapatan kotor
    total_persen_ha = luas_ha * persen_per_ha
    fee_hektare = pendapatan_kotor * (total_persen_ha / 100.0)

    # Pengembalian modal & biaya tambahan
    pengembalian_modal = min(modal, max(0.0, pendapatan_kotor - fee_hektare - biaya_lain))
    sisa_modal_belum_kembali = max(0.0, modal - pengembalian_modal)

    laba_bersih = pendapatan_kotor - fee_hektare - biaya_lain - pengembalian_modal
    bagian_mitra_sisa = max(0.0, laba_bersih * (porsi_mitra_sisa / 100.0))
    bagian_petani_sisa = max(0.0, laba_bersih - bagian_mitra_sisa)

    total_diterima_mitra = pengembalian_modal + fee_hektare + bagian_mitra_sisa
    total_diterima_petani = bagian_petani_sisa

    return {
        "total_persen_ha": total_persen_ha,
        "fee_hektare": fee_hektare,
        "pengembalian_modal": pengembalian_modal,
        "sisa_modal_belum_kembali": sisa_modal_belum_kembali,
        "laba_bersih": laba_bersih,
        "bagian_mitra_sisa": bagian_mitra_sisa,
        "bagian_petani_sisa": bagian_petani_sisa,
        "total_diterima_mitra": total_diterima_mitra,
        "total_diterima_petani": total_diterima_petani,
    }


def tampilkan_slip(data: dict, hasil: dict) -> str:
    garis = "=" * 54
    garis_tipis = "-" * 54
    lines = [
        garis,
        "SLIP PERHITUNGAN BAGI HASIL KEMITRAAN TEBU",
        garis,
        f"Tanggal         : {data['tanggal']}",
        f"Nama Mitra      : {data['nama_mitra']}",
        f"Pemilik/Petani  : {data['nama_petani']}",
        f"Lokasi / Blok   : {data['lokasi']}",
        f"Luas Lahan      : {data['luas_ha']:g} Ha",
        garis_tipis,
        f"Pendapatan Kotor  : {format_rp(data['pendapatan_kotor'])}",
        f"Fee Mitra ({data['persen_per_ha']:g}%/ha x {data['luas_ha']:g} ha = {hasil['total_persen_ha']:g}%)",
        f"                  : {format_rp(hasil['fee_hektare'])}",
        f"Biaya Tambahan    : {format_rp(data['biaya_lain'])}",
        f"Pengembalian Modal: {format_rp(hasil['pengembalian_modal'])} (Modal: {format_rp(data['modal'])})",
    ]
    if hasil["sisa_modal_belum_kembali"] > 0:
        lines.append(f"Sisa Modal Tertunda: {format_rp(hasil['sisa_modal_belum_kembali'])}")

    lines.extend([
        garis_tipis,
        f"Sisa / Laba Bersih: {format_rp(hasil['laba_bersih'])}",
        f"  - Mitra ({data['porsi_mitra_sisa']:g}%) : {format_rp(hasil['bagian_mitra_sisa'])}",
        f"  - Petani ({100 - data['porsi_mitra_sisa']:g}%): {format_rp(hasil['bagian_petani_sisa'])}",
        garis_tipis,
        f"TOTAL DITERIMA MITRA  : {format_rp(hasil['total_diterima_mitra'])}",
        f"TOTAL DITERIMA PETANI : {format_rp(hasil['total_diterima_petani'])}",
        garis,
    ])
    teks_slip = "\n".join(lines)
    print("\n" + teks_slip)
    return teks_slip


def simpan_ke_csv(data: dict, hasil: dict, nama_file: str = "riwayat_bagi_hasil_tebu.csv") -> None:
    file_baru = False
    try:
        with open(nama_file, "r", encoding="utf-8"):
            pass
    except FileNotFoundError:
        file_baru = True

    row = {
        "tanggal": data["tanggal"],
        "nama_mitra": data["nama_mitra"],
        "nama_petani": data["nama_petani"],
        "lokasi": data["lokasi"],
        "luas_ha": data["luas_ha"],
        "pendapatan_kotor": round(data["pendapatan_kotor"]),
        "modal": round(data["modal"]),
        "persen_per_ha": data["persen_per_ha"],
        "fee_hektare": round(hasil["fee_hektare"]),
        "biaya_lain": round(data["biaya_lain"]),
        "pengembalian_modal": round(hasil["pengembalian_modal"]),
        "laba_bersih": round(hasil["laba_bersih"]),
        "total_mitra": round(hasil["total_diterima_mitra"]),
        "total_petani": round(hasil["total_diterima_petani"]),
    }

    with open(nama_file, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        if file_baru:
            writer.writeheader()
        writer.writerow(row)

    print(f"[✓] Tersimpan ke '{nama_file}'.")


def simpan_slip_txt(teks_slip: str, nama_file: str = "slip_bagi_hasil_tebu.txt") -> None:
    with open(nama_file, "a", encoding="utf-8") as f:
        f.write(teks_slip + "\n\n")
    print(f"[✓] Slip ditambahkan ke '{nama_file}'.")


def jalankan_kalkulator() -> None:
    print("\n=== KALKULATOR BAGI HASIL MITRA TEBU ===\n")
    nama_mitra = baca_teks("Nama Mitra (default: Mitra): ", "Mitra")
    nama_petani = baca_teks("Nama Petani/Pemilik Lahan (default: Petani): ", "Petani")
    lokasi = baca_teks("Lokasi / Blok Kebun (default: Blok Utama): ", "Blok Utama")
    luas_ha = baca_float("Luas lahan (hektare): ")

    print("\nMode input pendapatan:")
    print("  1. Input langsung total pendapatan kotor (Rp)")
    print("  2. Hitung dari bobot tebu (ton) x harga per ton (Rp)")
    mode = baca_teks("Pilih mode [1/2] (default: 1): ", "1")

    if mode == "2":
        bobot_ton = baca_float("Bobot tebu (ton): ")
        harga_per_ton = baca_float("Harga per ton (Rp): ")
        pendapatan_kotor = bobot_ton * harga_per_ton
    else:
        pendapatan_kotor = baca_float("Total pendapatan kotor (Rp): ")

    modal = baca_float("Modal yang disetor mitra (Rp): ")
    persen_per_ha = baca_float("Persentase fee per hektare [default: 10]: ", boleh_kosong=True, default=10.0)
    biaya_lain = baca_float("Biaya tambahan operasional (Rp) [default: 0]: ", boleh_kosong=True, default=0.0)
    porsi_mitra_sisa = baca_float(
        "Bagi hasil sisa/laba bersih untuk Mitra (%) [default: 50]: ",
        boleh_kosong=True,
        default=50.0,
    )

    data = {
        "tanggal": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "nama_mitra": nama_mitra,
        "nama_petani": nama_petani,
        "lokasi": lokasi,
        "luas_ha": luas_ha,
        "pendapatan_kotor": pendapatan_kotor,
        "modal": modal,
        "persen_per_ha": persen_per_ha,
        "biaya_lain": biaya_lain,
        "porsi_mitra_sisa": porsi_mitra_sisa,
    }

    hasil = hitung_bagi_hasil(data)
    teks_slip = tampilkan_slip(data, hasil)

    simpan_ke_csv(data, hasil)
    simpan_txt = baca_teks("\nSimpan slip ke file .txt? [y/N]: ", "n").lower()
    if simpan_txt == "y":
        simpan_slip_txt(teks_slip)


if __name__ == "__main__":
    while True:
        jalankan_kalkulator()
        ulang = baca_teks("\nHitung transaksi lain? [y/N]: ", "n").lower()
        if ulang != "y":
            print("Selesai. Terima kasih!")
            break