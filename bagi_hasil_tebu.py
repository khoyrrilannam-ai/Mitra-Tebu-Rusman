import csv
from datetime import datetime

POS_PC = [
    "Olah tanah",
    "Tanam",
    "Pemupukan I",
    "Sulam",
    "Siang gulma",
    "Bumbun kecil",
    "Pemupukan II",
    "Bumbun besar",
    "Klentek",
    "Panen",
]

POS_RC = [
    "Serak sersah",
    "Kepras",
    "Putus akar",
    "Pemupukan I",
    "Sulam",
    "Siang gulma",
    "Bumbun kecil",
    "Pemupukan II",
    "Bumbun besar",
    "Klentek",
    "Panen",
]


def format_titik(nominal: float) -> str:
    """Format angka dengan pemisah ribuan titik (contoh: 50.000.000)."""
    negatif = nominal < 0
    angka = abs(round(nominal))
    hasil = f"{angka:,}".replace(",", ".")
    return f"-{hasil}" if negatif else hasil


def format_rp(nominal: float) -> str:
    """Format angka ke format Rupiah Indonesia (contoh: Rp 50.000.000)."""
    teks = format_titik(nominal)
    return f"-Rp {teks[1:]}" if teks.startswith("-") else f"Rp {teks}"


def baca_float(pesan: str, boleh_kosong: bool = False, default: float = 0.0) -> float:
    """Baca input angka dengan aman (mendukung pemisah ribuan titik atau koma desimal)."""
    while True:
        teks = input(pesan).strip()
        if teks == "" and boleh_kosong:
            return default

        bersih = teks.replace("Rp", "").replace("rp", "").replace(" ", "")
        if "," in bersih:
            bersih = bersih.replace(".", "").replace(",", ".")
        else:
            bagian = bersih.split(".")
            if len(bagian) > 1 and all(len(b) == 3 for b in bagian[1:]):
                bersih = "".join(bagian)

        try:
            return float(bersih)
        except ValueError:
            print("  [!] Masukkan angka yang valid (contoh: 25.000.000 atau 2,5).")


def baca_teks(pesan: str, default: str = "") -> str:
    teks = input(pesan).strip()
    return teks if teks else default


def input_modal_rinci(daftar_pos: list[str]) -> tuple[float, dict[str, float]]:
    """Input biaya per pos kegiatan dan kembalikan (total_modal, dict_rincian)."""
    rincian: dict[str, float] = {}
    total = 0.0
    print("\n--- Rincian Modal per Pos (kosongkan/tekan Enter untuk 0) ---")
    for idx, pos in enumerate(daftar_pos, start=1):
        nilai = baca_float(f"  {idx:2d}. {pos:<14} (Rp): ", boleh_kosong=True, default=0.0)
        nilai = max(0.0, nilai)
        rincian[pos] = nilai
        total += nilai
    print(f"  >> Total Modal Terhitung: {format_rp(total)}")
    return total, rincian


def hitung_bagi_hasil(data: dict) -> dict:
    luas_ha = data["luas_ha"]
    pendapatan_kotor = data["pendapatan_kotor"]
    modal = data["modal"]
    persen_per_ha = data["persen_per_ha"]
    biaya_lain = data["biaya_lain"]
    porsi_mitra_sisa = data["porsi_mitra_sisa"]

    total_persen_ha = luas_ha * persen_per_ha
    fee_hektare = pendapatan_kotor * (total_persen_ha / 100.0)

    sisa_setelah_fee_biaya = max(0.0, pendapatan_kotor - fee_hektare - biaya_lain)
    pengembalian_modal = min(modal, sisa_setelah_fee_biaya)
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
    garis = "=" * 56
    garis_tipis = "-" * 56
    porsi_petani = 100.0 - data["porsi_mitra_sisa"]

    lines = [
        garis,
        "SLIP PERHITUNGAN BAGI HASIL KEMITRAAN TEBU",
        garis,
        f"Tanggal          : {data['tanggal']}",
        f"Nama Mitra       : {data['nama_mitra']}",
        f"Pemilik/Petani   : {data['nama_petani']}",
        f"Lokasi / Blok    : {data['lokasi']}",
        f"Tipe Tanam       : {data['tipe_tanam']}",
        f"Luas Lahan       : {data['luas_ha']:g} Ha",
        garis_tipis,
        f"Pendapatan Kotor  : {format_rp(data['pendapatan_kotor'])}",
        f"Fee ({data['persen_per_ha']:g}%/ha x {data['luas_ha']:g} ha = {hasil['total_persen_ha']:g}%)",
        f"                   : {format_rp(hasil['fee_hektare'])}",
        f"Biaya Tambahan     : {format_rp(data['biaya_lain'])}",
        f"Total Modal Mitra  : {format_rp(data['modal'])}",
    ]

    for pos, nilai in data.get("rincian_modal", {}).items():
        if nilai > 0:
            lines.append(f"  - {pos:<16}: {format_rp(nilai)}")

    lines.append(f"Pengembalian Modal : {format_rp(hasil['pengembalian_modal'])}")
    if hasil["sisa_modal_belum_kembali"] > 0:
        lines.append(f"Sisa Modal Tertunda: {format_rp(hasil['sisa_modal_belum_kembali'])}")

    lines.extend([
        garis_tipis,
        f"Sisa / Laba Bersih : {format_rp(hasil['laba_bersih'])}",
        f"  - Mitra ({data['porsi_mitra_sisa']:g}%)  : {format_rp(hasil['bagian_mitra_sisa'])}",
        f"  - Petani ({porsi_petani:g}%) : {format_rp(hasil['bagian_petani_sisa'])}",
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
        "tipe_tanam": data["tipe_tanam"],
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

    print("\nTipe tanam:")
    print("  1. PC (Plant Cane)")
    print("  2. RC (Ratoon Cane)")
    pilihan_tipe = baca_teks("Pilih tipe tanam [1/2] (default: 1): ", "1")
    if pilihan_tipe == "2":
        tipe_tanam = "RC (Ratoon Cane)"
        daftar_pos = POS_RC
    else:
        tipe_tanam = "PC (Plant Cane)"
        daftar_pos = POS_PC

    luas_ha = baca_float("Luas lahan (hektare): ")

    print("\nMode input pendapatan:")
    print("  1. Input langsung total pendapatan kotor (Rp)")
    print("  2. Hitung dari bobot tebu (ton) x harga per ton (Rp)")
    mode = baca_teks("Pilih mode [1/2] (default: 1): ", "1")

    if mode == "2":
        bobot_ton = baca_float("Bobot tebu (ton): ")
        harga_per_ton = baca_float("Harga per ton (Rp): ")
        pendapatan_kotor = bobot_ton * harga_per_ton
        print(f"  >> Perkiraan Pendapatan Kotor: {format_rp(pendapatan_kotor)}")
    else:
        pendapatan_kotor = baca_float("Total pendapatan kotor (Rp): ")

    print("\nMode input modal mitra:")
    print("  1. Rincian per pos (PC / RC)")
    print("  2. Input langsung total modal (Rp)")
    mode_modal = baca_teks("Pilih mode modal [1/2] (default: 1): ", "1")

    rincian_modal: dict[str, float] = {}
    if mode_modal == "2":
        modal = baca_float("Modal yang disetor mitra (Rp): ")
    else:
        modal, rincian_modal = input_modal_rinci(daftar_pos)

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
        "tipe_tanam": tipe_tanam,
        "luas_ha": luas_ha,
        "pendapatan_kotor": pendapatan_kotor,
        "modal": modal,
        "rincian_modal": rincian_modal,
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