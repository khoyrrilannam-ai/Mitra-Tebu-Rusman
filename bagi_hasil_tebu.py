from datetime import datetime
import io

POS_PC = [
    "Olah tanah",
    "Tanam",
    "Pemupukan I",
    "Sulam",
    "Pengendalian gulma",
    "Bumbun",
    "Pemupukan II",
    "Klentek",
    "Panen",
]

POS_RC = [
    "Serak sersah",
    "Kepras",
    "Putus akar",
    "Pemupukan I",
    "Sulam",
    "Pengendalian gulma",
    "Bumbun",
    "Pemupukan II",
    "Klentek",
    "Panen",
]


def format_titik(nominal: float) -> str:
    negatif = nominal < 0
    angka = abs(round(nominal))
    hasil = f"{angka:,}".replace(",", ".")
    return f"-{hasil}" if negatif else hasil


def format_rp(nominal: float) -> str:
    teks = format_titik(nominal)
    return f"-Rp {teks[1:]}" if teks.startswith("-") else f"Rp {teks}"


def parse_nominal(teks: str, default: float = 0.0) -> float:
    if not teks:
        return default
    bersih = teks.strip().replace("Rp", "").replace("rp", "").replace(" ", "")
    if not bersih:
        return default

    if "," in bersih:
        bersih = bersih.replace(".", "").replace(",", ".")
    else:
        bagian = bersih.split(".")
        if len(bagian) > 1 and all(len(b) == 3 for b in bagian[1:]):
            bersih = "".join(bagian)

    try:
        val = float(bersih)
        return max(0.0, val)
    except ValueError:
        return default


def hitung_bagi_hasil(
    luas_ha: float,
    pendapatan_kotor: float,
    modal: float,
    persen_per_ha: float,
    biaya_lain: float,
    porsi_mitra_sisa: float,
    persen_do_per_ha: float = 0.0,
) -> dict:
    """
    - Fee per Hektare: diambil dari Total Modal Produksi x (% per ha * luas_ha) [bawaan 10%]
    - Jatah DO: diambil dari Total Pendapatan Kotor x (% DO per ha * luas_ha)
    - Bagian Bagi Sisa Hasil ke Mitra (%): diambil dari Pendapatan / Sisa Bersih
    - Total Diterima Mitra = Fee per Ha + Pengembalian Modal + Bagian Bagi Sisa Hasil ke Mitra (%)
    - Total Diterima DO = % Jatah DO
    - Total Diterima Petani = Bagian sisa hasil untuk Petani (dari Pendapatan Bersih)
    """
    total_persen_ha = luas_ha * persen_per_ha
    fee_hektare = modal * (total_persen_ha / 100.0)

    total_persen_do = luas_ha * persen_do_per_ha
    bagian_do = pendapatan_kotor * (total_persen_do / 100.0)

    sisa_setelah_potongan = max(0.0, pendapatan_kotor - fee_hektare - bagian_do - biaya_lain)
    pengembalian_modal = min(modal, sisa_setelah_potongan)
    sisa_modal_belum_kembali = max(0.0, modal - pengembalian_modal)

    laba_bersih = pendapatan_kotor - fee_hektare - bagian_do - biaya_lain - pengembalian_modal
    bagian_mitra_sisa = max(0.0, laba_bersih * (porsi_mitra_sisa / 100.0))
    bagian_petani_sisa = max(0.0, laba_bersih - bagian_mitra_sisa)

    total_diterima_mitra = fee_hektare + pengembalian_modal + bagian_mitra_sisa
    total_diterima_do = bagian_do
    total_diterima_petani = bagian_petani_sisa

    return {
        "total_persen_ha": total_persen_ha,
        "fee_hektare": fee_hektare,
        "total_persen_do": total_persen_do,
        "bagian_do": bagian_do,
        "pengembalian_modal": pengembalian_modal,
        "sisa_modal_belum_kembali": sisa_modal_belum_kembali,
        "laba_bersih": laba_bersih,
        "bagian_mitra_sisa": bagian_mitra_sisa,
        "bagian_petani_sisa": bagian_petani_sisa,
        "total_diterima_mitra": total_diterima_mitra,
        "total_diterima_petani": total_diterima_petani,
        "total_diterima_do": total_diterima_do,
    }


def buat_teks_slip(meta: dict, inputs: dict, hasil: dict, rincian_modal: dict) -> str:
    porsi_petani = 100.0 - inputs["porsi_mitra_sisa"]
    lines = [
        "==================================================",
        "SLIP PERHITUNGAN BAGI HASIL KEMITRAAN TEBU",
        "==================================================",
        f"Tanggal         : {meta['tanggal']}",
        f"Nama Mitra      : {meta['nama_mitra']}",
        f"Pemilik/Petani  : {meta['nama_petani']}",
        f"Lokasi / Blok   : {meta['lokasi']}",
        f"Tipe Tanam      : {meta['tipe_tanam']}",
        f"Luas Lahan      : {inputs['luas_ha']:g} Ha",
        "--------------------------------------------------",
        f"Pendapatan Kotor  : {format_rp(inputs['pendapatan_kotor'])}",
        f"Total Modal Prod. : {format_rp(inputs['modal'])}",
        f"Fee ({inputs['persen_per_ha']:g}%/ha x {inputs['luas_ha']:g} ha = {hasil['total_persen_ha']:g}% dr Modal)",
        f"                  : {format_rp(hasil['fee_hektare'])}",
        f"Jatah DO ({inputs['persen_do_per_ha']:g}%/ha x {inputs['luas_ha']:g} ha = {hasil['total_persen_do']:g}% dr Kotor)",
        f"                  : {format_rp(hasil['bagian_do'])}",
        f"Biaya Tambahan    : {format_rp(inputs['biaya_lain'])}",
    ]
    if rincian_modal:
        for pos, nilai in rincian_modal.items():
            if nilai > 0:
                lines.append(f"  - {pos:<18}: {format_rp(nilai)}")
    lines.append(f"Pengembalian Modal: {format_rp(hasil['pengembalian_modal'])}")
    if hasil["sisa_modal_belum_kembali"] > 0:
        lines.append(f"Sisa Modal Tertunda: {format_rp(hasil['sisa_modal_belum_kembali'])}")

    lines.extend([
        "--------------------------------------------------",
        f"Pendapatan Bersih : {format_rp(hasil['laba_bersih'])}",
        f"  - Mitra ({inputs['porsi_mitra_sisa']:g}%) : {format_rp(hasil['bagian_mitra_sisa'])}",
        f"  - Petani ({porsi_petani:g}%): {format_rp(hasil['bagian_petani_sisa'])}",
        "--------------------------------------------------",
        f"TOTAL DITERIMA MITRA  : {format_rp(hasil['total_diterima_mitra'])}",
        f"TOTAL DITERIMA PETANI : {format_rp(hasil['total_diterima_petani'])}",
        f"TOTAL DITERIMA DO     : {format_rp(hasil['total_diterima_do'])}",
        "==================================================",
    ])
    return "\n".join(lines)


def _bersihkan_latin(teks: str) -> str:
    return (
        teks.replace("×", "x")
        .replace("—", "-")
        .encode("latin-1", errors="replace")
        .decode("latin-1")
    )


def buat_pdf_rincian_dan_slip(
    meta: dict,
    inputs: dict,
    hasil: dict,
    rincian_modal: dict,
    teks_slip: str,
) -> bytes:
    """Membuat dokumen PDF berisi rincian biaya serta slip perhitungan."""
    try:
        from fpdf import FPDF

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=12)
        pdf.add_page()

        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(0, 8, _bersihkan_latin("RINCIAN BIAYA & SLIP BAGI HASIL TEBU"), ln=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(
            0,
            5,
            _bersihkan_latin(
                f"Tanggal: {meta['tanggal']} | Mitra: {meta['nama_mitra']} | "
                f"Petani: {meta['nama_petani']} | Blok: {meta['lokasi']} | "
                f"Tipe: {meta['tipe_tanam']} ({inputs['luas_ha']:g} Ha)"
            ),
            ln=True,
        )
        pdf.ln(3)

        pdf.set_font("Helvetica", "B", 11)
        pdf.set_fill_color(230, 242, 230)
        pdf.cell(0, 7, "1. Rincian Biaya & Komponen Pembagian", ln=True, fill=True)
        pdf.set_font("Helvetica", "", 9.5)

        porsi_petani = 100.0 - inputs["porsi_mitra_sisa"]
        komponen = [
            ("Pendapatan Kotor", format_rp(inputs["pendapatan_kotor"])),
            (f"Total Modal Produksi ({meta['tipe_tanam']})", format_rp(inputs["modal"])),
            (
                f"Fee Lahan ({inputs['persen_per_ha']:g}%/ha x {inputs['luas_ha']:g} ha = {hasil['total_persen_ha']:g}% dr Modal)",
                format_rp(hasil["fee_hektare"]),
            ),
            (
                f"Jatah DO ({inputs['persen_do_per_ha']:g}%/ha x {inputs['luas_ha']:g} ha = {hasil['total_persen_do']:g}% dr Kotor)",
                format_rp(hasil["bagian_do"]),
            ),
            ("Biaya Tambahan Operasional", format_rp(inputs["biaya_lain"])),
            ("Pengembalian Modal Mitra", format_rp(hasil["pengembalian_modal"])),
            ("Sisa Modal Belum Kembali", format_rp(hasil["sisa_modal_belum_kembali"])),
            ("Pendapatan / Sisa Bersih", format_rp(hasil["laba_bersih"])),
            (f"Bagian Bagi Sisa Hasil ke Mitra ({inputs['porsi_mitra_sisa']:g}%)", format_rp(hasil["bagian_mitra_sisa"])),
            (f"Bagian Sisa Hasil Petani ({porsi_petani:g}%)", format_rp(hasil["bagian_petani_sisa"])),
            ("TOTAL DITERIMA MITRA", format_rp(hasil["total_diterima_mitra"])),
            ("TOTAL DITERIMA PETANI", format_rp(hasil["total_diterima_petani"])),
            ("TOTAL DITERIMA DO", format_rp(hasil["total_diterima_do"])),
        ]

        for label, nilai in komponen:
            is_total = label.startswith("TOTAL ")
            pdf.set_font("Helvetica", "B" if is_total else "", 9.5)
            pdf.cell(125, 6, _bersihkan_latin(label), border=1)
            pdf.cell(61, 6, _bersihkan_latin(nilai), border=1, align="R", ln=True)

        pdf.ln(4)

        if rincian_modal:
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_fill_color(230, 242, 230)
            pdf.cell(
                0,
                7,
                _bersihkan_latin(f"2. Rincian Biaya Pos Modal ({meta['tipe_tanam']})"),
                ln=True,
                fill=True,
            )
            pdf.set_font("Helvetica", "", 9.5)
            for idx, (pos, nilai) in enumerate(rincian_modal.items(), start=1):
                pdf.cell(125, 6, _bersihkan_latin(f"{idx}. {pos}"), border=1)
                pdf.cell(61, 6, _bersihkan_latin(format_rp(nilai)), border=1, align="R", ln=True)

            pdf.set_font("Helvetica", "B", 9.5)
            pdf.cell(125, 6, "Total Rincian Pos Modal", border=1)
            pdf.cell(61, 6, _bersihkan_latin(format_rp(inputs["modal"])), border=1, align="R", ln=True)
            pdf.ln(4)

        pdf.set_font("Helvetica", "B", 11)
        pdf.set_fill_color(230, 242, 230)
        pdf.cell(0, 7, "3. Slip Perhitungan Bagi Hasil", ln=True, fill=True)
        pdf.ln(1)
        pdf.set_font("Courier", "", 8.5)
        for baris in teks_slip.splitlines():
            pdf.cell(0, 4.4, _bersihkan_latin(baris), ln=True)

        out = pdf.output(dest="S")
        if isinstance(out, (bytes, bytearray)):
            return bytes(out)
        return out.encode("latin-1")

    except ImportError:
        porsi_petani = 100.0 - inputs["porsi_mitra_sisa"]
        baris_rincian = [
            f"Rincian Biaya ({meta['tipe_tanam']}):",
            f"  Pendapatan Kotor: {format_rp(inputs['pendapatan_kotor'])}",
            f"  Total Modal Produksi: {format_rp(inputs['modal'])}",
            f"  Fee Lahan ({hasil['total_persen_ha']:g}% dr Modal): {format_rp(hasil['fee_hektare'])}",
            f"  Jatah DO ({hasil['total_persen_do']:g}% dr Kotor): {format_rp(hasil['bagian_do'])}",
            f"  Biaya Tambahan Operasional: {format_rp(inputs['biaya_lain'])}",
        ]
        for pos, nilai in rincian_modal.items():
            baris_rincian.append(f"    - {pos}: {format_rp(nilai)}")
        baris_rincian.extend([
            f"  Pengembalian Modal: {format_rp(hasil['pengembalian_modal'])}",
            f"  Pendapatan Bersih: {format_rp(hasil['laba_bersih'])}",
            f"  Total Diterima Mitra ({inputs['porsi_mitra_sisa']:g}%): {format_rp(hasil['total_diterima_mitra'])}",
            f"  Total Diterima Petani ({porsi_petani:g}%): {format_rp(hasil['total_diterima_petani'])}",
            f"  Total Diterima DO: {format_rp(hasil['total_diterima_do'])}",
            "",
        ])
        gabungan = "\n".join(baris_rincian) + teks_slip
        teks_pdf = (
            _bersihkan_latin(gabungan)
            .replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
        )

        stream_lines = ["BT", "/F1 9 Tf", "40 760 Td", "12 TL"]
        for i, line in enumerate(teks_pdf.splitlines()):
            if i == 0:
                stream_lines.append(f"({line}) Tj")
            else:
                stream_lines.append(f"T* ({line}) Tj")
        stream_lines.append("ET")
        stream_data = "\n".join(stream_lines).encode("latin-1")

        buf = io.BytesIO()
        buf.write(b"%PDF-1.4\n")
        offsets = []

        def add_obj(obj_id: int, body: bytes):
            offsets.append((obj_id, buf.tell()))
            buf.write(f"{obj_id} 0 obj\n".encode("latin-1"))
            buf.write(body + b"\nendobj\n")

        add_obj(1, b"<< /Type /Catalog /Pages 2 0 R >>")
        add_obj(2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
        add_obj(
            3,
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        )
        add_obj(4, b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
        add_obj(
            5,
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream",
        )

        xref_pos = buf.tell()
        buf.write(f"xref\n0 {len(offsets) + 1}\n".encode("latin-1"))
        buf.write(b"0000000000 65535 f \n")
        for _, off in offsets:
            buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
        buf.write(
            f"trailer\n<< /Size {len(offsets) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode("latin-1")
        )
        return buf.getvalue()