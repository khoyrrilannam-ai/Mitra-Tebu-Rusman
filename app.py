from datetime import datetime
import io
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Kalkulator Bagi Hasil Tebu",
    page_icon="🌾",
    layout="wide",
)

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.8rem;
            padding-bottom: 2rem;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.45rem;
            font-weight: 700;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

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


def input_rupiah_bertitik(label: str, key: str, default_val: float, help_text: str = "") -> float:
    state_key = f"rupiah_{key}"
    if state_key not in st.session_state:
        st.session_state[state_key] = format_titik(default_val)

    def _on_change():
        nilai_angka = parse_nominal(st.session_state[state_key], default=default_val)
        st.session_state[state_key] = format_titik(nilai_angka)

    teks_input = st.text_input(
        label,
        key=state_key,
        on_change=_on_change,
        help=help_text or "Ketik angka (dengan atau tanpa titik), otomatis diformat dengan titik.",
    )
    return parse_nominal(teks_input, default=default_val)


def hitung_bagi_hasil(
    luas_ha: float,
    pendapatan_kotor: float,
    modal: float,
    persen_per_ha: float,
    biaya_lain: float,
    porsi_mitra_sisa: float,
) -> dict:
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
        f"Fee ({inputs['persen_per_ha']:g}%/ha x {inputs['luas_ha']:g} ha = {hasil['total_persen_ha']:g}%)",
        f"                  : {format_rp(hasil['fee_hektare'])}",
        f"Biaya Tambahan    : {format_rp(inputs['biaya_lain'])}",
        f"Total Modal Mitra : {format_rp(inputs['modal'])}",
    ]
    if rincian_modal:
        for pos, nilai in rincian_modal.items():
            if nilai > 0:
                lines.append(f"  - {pos:<16}: {format_rp(nilai)}")
    lines.append(f"Pengembalian Modal: {format_rp(hasil['pengembalian_modal'])}")
    if hasil["sisa_modal_belum_kembali"] > 0:
        lines.append(f"Sisa Modal Tertunda: {format_rp(hasil['sisa_modal_belum_kembali'])}")

    lines.extend([
        "--------------------------------------------------",
        f"Sisa / Laba Bersih: {format_rp(hasil['laba_bersih'])}",
        f"  - Mitra ({inputs['porsi_mitra_sisa']:g}%) : {format_rp(hasil['bagian_mitra_sisa'])}",
        f"  - Petani ({porsi_petani:g}%): {format_rp(hasil['bagian_petani_sisa'])}",
        "--------------------------------------------------",
        f"TOTAL DITERIMA MITRA  : {format_rp(hasil['total_diterima_mitra'])}",
        f"TOTAL DITERIMA PETANI : {format_rp(hasil['total_diterima_petani'])}",
        "==================================================",
    ])
    return "\n".join(lines)


if "riwayat" not in st.session_state:
    st.session_state.riwayat = []

st.title("🌾 Kalkulator Bagi Hasil Kemitraan Tebu")
st.caption("Skema pengembalian modal (PC/RC), fee persentase per hektare (default 10%/ha), dan pembagian sisa hasil.")

col_input, col_output = st.columns([1.08, 1.22], gap="large")

with col_input:
    st.subheader("Data Kemitraan & Input")

    with st.container(border=True):
        c1, c2 = st.columns(2)
        nama_mitra = c1.text_input("Nama Mitra", value="Mitra Utama")
        nama_petani = c2.text_input("Nama Petani / Pemilik Lahan", value="Petani")
        lokasi = st.text_input("Lokasi / Blok Kebun", value="Blok 1")
        t1, t2 = st.columns(2)
        tipe_tanam = t1.selectbox("Tipe Tanam", ["PC (Plant Cane)", "RC (Ratoon Cane)"])
        luas_ha = t2.number_input("Luas Lahan (Hektare)", min_value=0.01, value=1.0, step=0.25)

    with st.container(border=True):
        mode_pendapatan = st.radio(
            "Sumber Pendapatan Kotor",
            ["Input langsung (Rp)", "Hitung dari Bobot (ton) × Harga/ton (Rp)"],
            horizontal=False,
        )
        if mode_pendapatan == "Input langsung (Rp)":
            pendapatan_kotor = input_rupiah_bertitik(
                "Total Pendapatan Kotor (Rp)",
                key="pendapatan_kotor",
                default_val=50_000_000.0,
            )
        else:
            b1, b2 = st.columns(2)
            bobot_ton = b1.number_input("Bobot Tebu (ton)", min_value=0.0, value=60.0, step=1.0)
            harga_per_ton = input_rupiah_bertitik(
                "Harga per Ton (Rp)",
                key="harga_per_ton",
                default_val=850_000.0,
            )
            pendapatan_kotor = bobot_ton * harga_per_ton
            st.info(f"Perkiraan Pendapatan Kotor: **{format_rp(pendapatan_kotor)}**")

    with st.container(border=True):
        mode_modal = st.radio(
            "Input Modal Disetor Mitra",
            ["Rincian per pos (PC / RC)", "Input langsung total modal (Rp)"],
            horizontal=True,
        )

        rincian_modal = {}
        if mode_modal == "Rincian per pos (PC / RC)":
            daftar_pos = POS_PC if tipe_tanam.startswith("PC") else POS_RC
            st.caption(f"Isi biaya untuk **{tipe_tanam}** (otomatis terjumlah ke Total Modal):")
            total_pos = 0.0
            for idx, pos in enumerate(daftar_pos):
                slug = pos.lower().replace(" ", "_")
                prefix = "pc" if tipe_tanam.startswith("PC") else "rc"
                val_pos = input_rupiah_bertitik(
                    f"{idx + 1}. {pos} (Rp)",
                    key=f"{prefix}_{slug}",
                    default_val=0.0,
                )
                rincian_modal[pos] = val_pos
                total_pos += val_pos
            modal = total_pos
            st.success(f"Total Modal {tipe_tanam}: **{format_rp(modal)}**")
        else:
            modal = input_rupiah_bertitik(
                "Modal Disetor Mitra (Rp)",
                key="modal_langsung",
                default_val=15_000_000.0,
            )

        p1, p2 = st.columns(2)
        persen_per_ha = p1.number_input("Fee per Hektare (%)", min_value=0.0, value=10.0, step=1.0)
        porsi_mitra_sisa = p2.number_input(
            "Bagi Sisa Hasil ke Mitra (%)",
            min_value=0.0,
            max_value=100.0,
            value=50.0,
            step=5.0,
        )
        biaya_lain = input_rupiah_bertitik(
            "Biaya Tambahan Operasional (Rp)",
            key="biaya_lain",
            default_val=0.0,
        )

    simpan_klik = st.button("Simpan ke Riwayat Sesi", type="primary", width="stretch")

inputs_data = {
    "luas_ha": luas_ha,
    "pendapatan_kotor": pendapatan_kotor,
    "modal": modal,
    "persen_per_ha": persen_per_ha,
    "biaya_lain": biaya_lain,
    "porsi_mitra_sisa": porsi_mitra_sisa,
}
meta_data = {
    "tanggal": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "nama_mitra": nama_mitra.strip() or "Mitra",
    "nama_petani": nama_petani.strip() or "Petani",
    "lokasi": lokasi.strip() or "Blok Utama",
    "tipe_tanam": tipe_tanam,
}

hasil = hitung_bagi_hasil(**inputs_data)
teks_slip = buat_teks_slip(meta_data, inputs_data, hasil, rincian_modal)

if simpan_klik:
    st.session_state.riwayat.append({
        "Tanggal": meta_data["tanggal"],
        "Mitra": meta_data["nama_mitra"],
        "Petani": meta_data["nama_petani"],
        "Lokasi": meta_data["lokasi"],
        "Tipe": meta_data["tipe_tanam"],
        "Luas (Ha)": luas_ha,
        "Pendapatan Kotor": format_rp(pendapatan_kotor),
        "Fee Ha (%)": hasil["total_persen_ha"],
        "Nominal Fee Ha": format_rp(hasil["fee_hektare"]),
        "Biaya Lain": format_rp(biaya_lain),
        "Modal": format_rp(modal),
        "Kembali Modal": format_rp(hasil["pengembalian_modal"]),
        "Laba Bersih": format_rp(hasil["laba_bersih"]),
        "Total Mitra": format_rp(hasil["total_diterima_mitra"]),
        "Total Petani": format_rp(hasil["total_diterima_petani"]),
    })
    st.success("Perhitungan ditambahkan ke riwayat sesi.")

with col_output:
    st.subheader("Ringkasan Hasil")

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Diterima Mitra", format_rp(hasil["total_diterima_mitra"]))
    m2.metric("Total Diterima Petani", format_rp(hasil["total_diterima_petani"]))
    m3.metric("Sisa / Laba Bersih", format_rp(hasil["laba_bersih"]))

    with st.container(border=True):
        st.markdown("**Rincian Komponen Perhitungan**")
        rincian_df = pd.DataFrame([
            {"Komponen": "Pendapatan Kotor", "Nilai": format_rp(pendapatan_kotor)},
            {
                "Komponen": f"Fee Lahan ({persen_per_ha:g}%/ha × {luas_ha:g} ha = {hasil['total_persen_ha']:g}%)",
                "Nilai": format_rp(hasil["fee_hektare"]),
            },
            {"Komponen": "Biaya Tambahan Operasional", "Nilai": format_rp(biaya_lain)},
            {"Komponen": f"Total Modal Mitra ({tipe_tanam})", "Nilai": format_rp(modal)},
            {"Komponen": "Pengembalian Modal Mitra", "Nilai": format_rp(hasil["pengembalian_modal"])},
            {"Komponen": "Sisa Modal Belum Kembali", "Nilai": format_rp(hasil["sisa_modal_belum_kembali"])},
            {
                "Komponen": f"Bagian Sisa Hasil Mitra ({porsi_mitra_sisa:g}%)",
                "Nilai": format_rp(hasil["bagian_mitra_sisa"]),
            },
            {
                "Komponen": f"Bagian Sisa Hasil Petani ({100 - porsi_mitra_sisa:g}%)",
                "Nilai": format_rp(hasil["bagian_petani_sisa"]),
            },
        ])
        st.dataframe(rincian_df, hide_index=True, width="stretch")

    if rincian_modal:
        with st.container(border=True):
            st.markdown(f"**Rincian Pos Modal ({tipe_tanam})**")
            pos_df = pd.DataFrame([
                {"Pos Kegiatan": pos, "Biaya": format_rp(nilai)}
                for pos, nilai in rincian_modal.items()
            ])
            st.dataframe(pos_df, hide_index=True, width="stretch")

    st.markdown("**Slip Teks (Siap Salin / Unduh)**")
    st.code(teks_slip, language="text")
    st.download_button(
        label="Unduh Slip (.txt)",
        data=teks_slip.encode("utf-8"),
        file_name="slip_bagi_hasil_tebu.txt",
        mime="text/plain",
    )

if st.session_state.riwayat:
    st.divider()
    st.subheader("Riwayat Perhitungan (Sesi Aktif)")
    df_riwayat = pd.DataFrame(st.session_state.riwayat)
    st.dataframe(df_riwayat, width="stretch")

    buf = io.StringIO()
    df_riwayat.to_csv(buf, index=False)
    c_dl, c_clr = st.columns([1, 4])
    c_dl.download_button(
        label="Unduh Riwayat (.csv)",
        data=buf.getvalue().encode("utf-8"),
        file_name="riwayat_bagi_hasil_tebu.csv",
        mime="text/csv",
    )
    if c_clr.button("Bersihkan Riwayat"):
        st.session_state.riwayat = []
        st.rerun()