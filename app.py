from datetime import datetime
import io
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from bagi_hasil_tebu import (
    POS_PC,
    POS_RC,
    buat_pdf_rincian_dan_slip,
    buat_teks_slip,
    format_rp,
    format_titik,
    hitung_bagi_hasil,
    parse_nominal,
)

URL_GAMBAR_TEBU = "https://sumbersaripetung.com/wp-content/uploads/2014/11/sumbersaripetung-perkebunan-tebu.jpg"

st.set_page_config(
    page_title="Kalkulator Bagi Hasil Tebu",
    page_icon="🌾",
    layout="wide",
)

if "riwayat" not in st.session_state:
    st.session_state.riwayat = []

if "tampil_semua_pos" not in st.session_state:
    st.session_state.tampil_semua_pos = True

if "fokus_ringkasan" not in st.session_state:
    st.session_state.fokus_ringkasan = False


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


st.markdown(
    f"""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap');

        .stApp {{
            background: linear-gradient(180deg, #E8F2E5 0%, #F4F8F2 42%, #EAF3E7 100%);
            font-family: 'Plus Jakarta Sans', sans-serif;
            color: #182C1F;
        }}

        .block-container {{
            padding-top: 1.1rem !important;
            padding-bottom: 2.2rem !important;
            max-width: 1320px !important;
        }}

        header[data-testid="stHeader"] {{
            background: transparent !important;
        }}

        .tebu-hero {{
            position: relative;
            background:
                linear-gradient(
                    95deg,
                    rgba(13, 74, 38, 0.94) 0%,
                    rgba(22, 102, 49, 0.85) 52%,
                    rgba(34, 115, 52, 0.55) 100%
                ),
                url("{URL_GAMBAR_TEBU}");
            background-size: cover;
            background-position: right center;
            border-radius: 20px;
            padding: 24px 30px 32px 30px;
            color: #FFFFFF;
            box-shadow: 0 12px 26px rgba(19, 78, 41, 0.24);
            margin-bottom: 12px;
            border: 1px solid rgba(255, 255, 255, 0.28);
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
            overflow: hidden;
        }}

        .tebu-hero-left {{
            display: flex;
            align-items: center;
            gap: 16px;
            position: relative;
            z-index: 2;
        }}

        .tebu-hero-icon {{
            width: 56px;
            height: 56px;
            border-radius: 16px;
            background: rgba(255, 255, 255, 0.18);
            backdrop-filter: blur(6px);
            border: 1px solid rgba(255, 255, 255, 0.34);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 28px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18);
        }}

        .tebu-hero-title {{
            font-size: 1.72rem;
            font-weight: 800;
            margin: 0;
            letter-spacing: -0.02em;
            color: #FFFFFF;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
        }}

        .tebu-hero-sub {{
            margin: 3px 0 0 0;
            font-size: 0.92rem;
            color: #E8F8EC;
            text-shadow: 0 1px 6px rgba(0, 0, 0, 0.35);
        }}

        .tebu-hero-right {{
            display: flex;
            align-items: center;
            gap: 12px;
            position: relative;
            z-index: 2;
        }}

        .tebu-banner-thumb {{
            width: 112px;
            height: 64px;
            object-fit: cover;
            border-radius: 12px;
            border: 2px solid rgba(255, 255, 255, 0.42);
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
        }}

        .tebu-slogan {{
            background: rgba(12, 48, 25, 0.78);
            backdrop-filter: blur(8px);
            border: 1px solid rgba(255, 255, 255, 0.30);
            border-radius: 14px;
            padding: 11px 20px;
            font-size: 0.92rem;
            font-weight: 800;
            color: #F7CE46;
            text-align: center;
            letter-spacing: 0.01em;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.22);
        }}

        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background: #FFFFFF !important;
            border-radius: 18px !important;
            border: 1px solid #DCE7DA !important;
            box-shadow: 0 8px 22px rgba(21, 56, 34, 0.06) !important;
        }}

        .card-title-bar {{
            font-size: 1.08rem;
            font-weight: 800;
            color: #163321;
            padding-bottom: 10px;
            margin-bottom: 12px;
            border-bottom: 1.5px solid #ECF3EA;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
        }}

        .sub-title-bar {{
            font-size: 0.94rem;
            font-weight: 700;
            color: #1E472D;
            margin-top: 6px;
            margin-bottom: 6px;
            display: flex;
            align-items: center;
            gap: 6px;
        }}

        .kpi-row {{
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 12px;
            margin-bottom: 14px;
        }}

        @media (max-width: 900px) {{
            .kpi-row {{
                grid-template-columns: 1fr;
            }}
            .tebu-banner-thumb {{
                display: none;
            }}
        }}

        .kpi-box {{
            border-radius: 16px;
            padding: 15px 12px;
            text-align: center;
            box-shadow: 0 8px 18px rgba(0, 0, 0, 0.08);
        }}

        .kpi-box-mitra {{
            background: linear-gradient(145deg, #2A7933 0%, #3E9A44 100%);
            color: #FFFFFF;
        }}

        .kpi-box-petani {{
            background: linear-gradient(145deg, #F6C328 0%, #F9D74B 100%);
            color: #1B2D18;
        }}

        .kpi-box-do {{
            background: linear-gradient(145deg, #1D5C2C 0%, #2C7A3B 100%);
            color: #FFFFFF;
        }}

        .kpi-icon {{
            width: 36px;
            height: 36px;
            border-radius: 50%;
            margin: 0 auto 7px auto;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 18px;
        }}

        .kpi-box-mitra .kpi-icon,
        .kpi-box-do .kpi-icon {{
            background: rgba(255, 255, 255, 0.18);
        }}

        .kpi-box-petani .kpi-icon {{
            background: rgba(27, 45, 24, 0.12);
        }}

        .kpi-title {{
            font-size: 0.79rem;
            font-weight: 700;
            line-height: 1.25;
            margin-bottom: 5px;
        }}

        .kpi-num {{
            font-size: clamp(1.02rem, 1.4vw, 1.32rem);
            font-weight: 800;
            white-space: nowrap;
            letter-spacing: -0.02em;
        }}

        .tebu-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.85rem;
            border: 1px solid #E2ECE0;
            border-radius: 12px;
            overflow: hidden;
        }}

        .tebu-table thead th {{
            background: #EBF4E9;
            color: #1A422A;
            font-weight: 700;
            padding: 8px 12px;
            text-align: left;
            border-bottom: 1px solid #D7E5D5;
            white-space: nowrap;
        }}

        .tebu-table thead th:last-child {{
            text-align: right;
        }}

        .tebu-table tbody td {{
            padding: 7px 12px;
            border-bottom: 1px solid #EFF5EE;
            color: #243A2C;
        }}

        .tebu-table tbody tr:nth-child(even) {{
            background: #FAFDF9;
        }}

        .tebu-table tbody td:last-child {{
            text-align: right;
            font-family: 'JetBrains Mono', monospace;
            font-weight: 600;
            color: #163522;
            white-space: nowrap;
        }}

        .slip-pre {{
            background: #1B2820;
            color: #E5F3E8;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.72rem;
            line-height: 1.45;
            padding: 12px;
            border-radius: 12px;
            border: 1px solid #2D4636;
            white-space: pre-wrap;
            overflow-x: auto;
            margin-bottom: 8px;
        }}

        .tebu-info {{
            background: linear-gradient(135deg, #276E31 0%, #378A3E 100%);
            color: #FFFFFF;
            border-radius: 14px;
            padding: 12px 16px;
            display: flex;
            align-items: center;
            gap: 12px;
            margin-top: 12px;
            box-shadow: 0 4px 12px rgba(39, 110, 49, 0.2);
        }}

        .tebu-info-badge {{
            width: 30px;
            height: 30px;
            border-radius: 50%;
            background: #F6C834;
            color: #1A2E1A;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            flex-shrink: 0;
        }}

        .tebu-info strong {{
            display: block;
            font-size: 0.85rem;
        }}

        .tebu-info span {{
            font-size: 0.78rem;
            color: #E3F6E6;
        }}

        .stButton > button[kind="primary"] {{
            background: linear-gradient(135deg, #2A7933 0%, #3E9A44 100%) !important;
            color: #FFFFFF !important;
            border: none !important;
            border-radius: 12px !important;
            font-weight: 700 !important;
            padding: 0.6rem 1.1rem !important;
        }}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div class="tebu-hero">
        <div class="tebu-hero-left">
            <div class="tebu-hero-icon">🌾</div>
            <div>
                <h1 class="tebu-hero-title">Kalkulator Bagi Hasil Kemitraan Tebu</h1>
                <p class="tebu-hero-sub">Hitung pembagian hasil panen tebu dengan mudah dan akurat</p>
            </div>
        </div>
        <div class="tebu-hero-right">
            <img src="{URL_GAMBAR_TEBU}" alt="Perkebunan Tebu" class="tebu-banner-thumb" />
            <div class="tebu-slogan">
                🌿 Mitra Mandiri Rusman
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

nav1, nav2, _ = st.columns([1.45, 1.35, 3.2])
with nav1:
    if st.button(
        "🧮 Data Kemitraan & Input",
        use_container_width=True,
        type="primary" if not st.session_state.fokus_ringkasan else "secondary",
    ):
        st.session_state.fokus_ringkasan = False
        st.rerun()
with nav2:
    if st.button(
        "📊 Ringkasan Hasil",
        use_container_width=True,
        type="primary" if st.session_state.fokus_ringkasan else "secondary",
    ):
        st.session_state.fokus_ringkasan = True
        st.rerun()

if not st.session_state.fokus_ringkasan:
    col_input, col_output = st.columns([1.08, 1.22], gap="large")
    input_container = col_input.container(border=True)
    output_container = col_output.container(border=True)
else:
    output_container = st.container(border=True)
    input_container = None

nama_mitra = st.session_state.get("inp_nama_mitra", "Mitra Utama")
nama_petani = st.session_state.get("inp_nama_petani", "Petani")
lokasi = st.session_state.get("inp_lokasi", "Blok 1")
tipe_tanam = st.session_state.get("inp_tipe_tanam", "PC (Plant Cane)")
luas_ha = st.session_state.get("inp_luas_ha", 1.0)
mode_pendapatan = st.session_state.get("inp_mode_pendapatan", "Input langsung (Rp)")
pendapatan_kotor = parse_nominal(
    st.session_state.get("rupiah_pendapatan_kotor", "50.000.000"),
    default=50_000_000.0,
)
if mode_pendapatan != "Input langsung (Rp)":
    bobot_ton = st.session_state.get("inp_bobot_ton", 60.0)
    harga_per_ton = parse_nominal(
        st.session_state.get("rupiah_harga_per_ton", "850.000"),
        default=850_000.0,
    )
    pendapatan_kotor = bobot_ton * harga_per_ton

mode_modal = st.session_state.get("inp_mode_modal", "Rincian per pos (PC / RC)")
rincian_modal = {}
if mode_modal == "Rincian per pos (PC / RC)":
    daftar_pos = POS_PC if tipe_tanam.startswith("PC") else POS_RC
    prefix = "pc" if tipe_tanam.startswith("PC") else "rc"
    for pos in daftar_pos:
        slug = pos.lower().replace(" ", "_")
        rincian_modal[pos] = parse_nominal(
            st.session_state.get(f"rupiah_{prefix}_{slug}", "0"),
            default=0.0,
        )
    modal = sum(rincian_modal.values())
else:
    modal = parse_nominal(
        st.session_state.get("rupiah_modal_langsung", "15.000.000"),
        default=15_000_000.0,
    )

persen_per_ha = st.session_state.get("inp_persen_per_ha", 10.0)
persen_do_per_ha = st.session_state.get("inp_persen_do_per_ha", 0.0)
porsi_mitra_sisa = st.session_state.get("inp_porsi_mitra_sisa", 50.0)
biaya_lain = parse_nominal(st.session_state.get("rupiah_biaya_lain", "0"), default=0.0)

hitung_klik = False
simpan_klik = False

if input_container is not None:
    with input_container:
        st.markdown('<div class="card-title-bar">🌿 Data Kemitraan &amp; Input</div>', unsafe_allow_html=True)

        st.markdown('<div class="sub-title-bar">👥 Data Mitra</div>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        nama_mitra = c1.text_input("Nama Mitra", value=nama_mitra, key="inp_nama_mitra")
        nama_petani = c2.text_input("Nama Petani / Pemilik Lahan", value=nama_petani, key="inp_nama_petani")
        lokasi = st.text_input("Lokasi / Blok Kebun", value=lokasi, key="inp_lokasi")

        t1, t2 = st.columns(2)
        tipe_tanam = t1.selectbox(
            "Tipe Tanam",
            ["PC (Plant Cane)", "RC (Ratoon Cane)"],
            index=0 if tipe_tanam.startswith("PC") else 1,
            key="inp_tipe_tanam",
        )
        luas_ha = t2.number_input(
            "Luas Lahan (Hektare)",
            min_value=0.01,
            value=float(luas_ha),
            step=0.25,
            key="inp_luas_ha",
        )

        st.divider()

        st.markdown('<div class="sub-title-bar">🚜 Sumber Pendapatan Kotor</div>', unsafe_allow_html=True)
        mode_pendapatan = st.radio(
            "Sumber Pendapatan Kotor",
            ["Input langsung (Rp)", "Hitung dari Bobot (ton) × Harga/ton (Rp)"],
            index=0 if mode_pendapatan == "Input langsung (Rp)" else 1,
            horizontal=False,
            label_visibility="collapsed",
            key="inp_mode_pendapatan",
        )
        if mode_pendapatan == "Input langsung (Rp)":
            pendapatan_kotor = input_rupiah_bertitik(
                "Total Pendapatan Kotor (Rp)",
                key="pendapatan_kotor",
                default_val=50_000_000.0,
            )
        else:
            b1, b2 = st.columns(2)
            bobot_ton = b1.number_input("Bobot Tebu (ton)", min_value=0.0, value=60.0, step=1.0, key="inp_bobot_ton")
            harga_per_ton = input_rupiah_bertitik(
                "Harga per Ton (Rp)",
                key="harga_per_ton",
                default_val=850_000.0,
            )
            pendapatan_kotor = bobot_ton * harga_per_ton
            st.info(f"Perkiraan Pendapatan Kotor: **{format_rp(pendapatan_kotor)}**")

        st.divider()

        st.markdown('<div class="sub-title-bar">⚙️ Input Modal Disetor Mitra</div>', unsafe_allow_html=True)
        mode_modal = st.radio(
            "Input Modal Disetor Mitra",
            ["Rincian per pos (PC / RC)", "Input langsung total modal (Rp)"],
            index=0 if mode_modal == "Rincian per pos (PC / RC)" else 1,
            horizontal=True,
            label_visibility="collapsed",
            key="inp_mode_modal",
        )

        rincian_modal = {}
        if mode_modal == "Rincian per pos (PC / RC)":
            daftar_pos = POS_PC if tipe_tanam.startswith("PC") else POS_RC
            st.caption(f"Isi biaya untuk **{tipe_tanam}** (otomatis terjumlah ke Total Modal):")

            pos_ditampilkan = daftar_pos if st.session_state.tampil_semua_pos else daftar_pos[:5]
            for pos in daftar_pos:
                slug = pos.lower().replace(" ", "_")
                prefix = "pc" if tipe_tanam.startswith("PC") else "rc"
                if pos in pos_ditampilkan:
                    val_pos = input_rupiah_bertitik(
                        f"{daftar_pos.index(pos) + 1}. {pos} (Rp)",
                        key=f"{prefix}_{slug}",
                        default_val=0.0,
                    )
                else:
                    val_pos = parse_nominal(
                        st.session_state.get(f"rupiah_{prefix}_{slug}", "0"),
                        default=0.0,
                    )
                rincian_modal[pos] = val_pos

            modal = sum(rincian_modal.values())
            st.success(f"Total Modal {tipe_tanam}: **{format_rp(modal)}**")

            if st.button(
                "＋ Tampilkan Semua Pos Modal" if not st.session_state.tampil_semua_pos else "Ringkas Pos Modal",
                use_container_width=True,
            ):
                st.session_state.tampil_semua_pos = not st.session_state.tampil_semua_pos
                st.rerun()
        else:
            modal = input_rupiah_bertitik(
                "Modal Disetor Mitra (Rp)",
                key="modal_langsung",
                default_val=15_000_000.0,
            )
            rincian_modal = {}

        p1, p2 = st.columns(2)
        persen_per_ha = p1.number_input(
            "Fee per Hektare (% dr Modal)",
            min_value=0.0,
            value=float(persen_per_ha),
            step=1.0,
            key="inp_persen_per_ha",
        )
        persen_do_per_ha = p2.number_input(
            "% Jatah DO per Hektare (dr Kotor)",
            min_value=0.0,
            value=float(persen_do_per_ha),
            step=0.5,
            key="inp_persen_do_per_ha",
        )

        porsi_mitra_sisa = st.number_input(
            "Bagian Bagi Sisa Hasil ke Mitra (% dr Bersih)",
            min_value=0.0,
            max_value=100.0,
            value=float(porsi_mitra_sisa),
            step=5.0,
            key="inp_porsi_mitra_sisa",
        )
        biaya_lain = input_rupiah_bertitik(
            "Biaya Tambahan Operasional (Rp)",
            key="biaya_lain",
            default_val=0.0,
        )

        st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)
        hitung_klik = st.button("🧮 Hitung Sekarang  ›", type="primary", use_container_width=True)
        simpan_klik = st.button("Simpan ke Riwayat Sesi", use_container_width=True)

inputs_data = {
    "luas_ha": luas_ha,
    "pendapatan_kotor": pendapatan_kotor,
    "modal": modal,
    "persen_per_ha": persen_per_ha,
    "biaya_lain": biaya_lain,
    "porsi_mitra_sisa": porsi_mitra_sisa,
    "persen_do_per_ha": persen_do_per_ha,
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
pdf_bytes = buat_pdf_rincian_dan_slip(meta_data, inputs_data, hasil, rincian_modal, teks_slip)

if hitung_klik:
    st.session_state.fokus_ringkasan = True
    st.toast("Perhitungan diperbarui & Ringkasan Hasil diaktifkan!", icon="🌾")
    st.rerun()

if simpan_klik:
    st.session_state.riwayat.append({
        "Tanggal": meta_data["tanggal"],
        "Mitra": meta_data["nama_mitra"],
        "Petani": meta_data["nama_petani"],
        "Lokasi": meta_data["lokasi"],
        "Tipe": meta_data["tipe_tanam"],
        "Luas (Ha)": luas_ha,
        "Pendapatan Kotor": format_rp(pendapatan_kotor),
        "Modal Produksi": format_rp(modal),
        "Fee Ha (% dr Modal)": hasil["total_persen_ha"],
        "Nominal Fee Ha": format_rp(hasil["fee_hektare"]),
        "Jatah DO": format_rp(hasil["bagian_do"]),
        "Biaya Lain": format_rp(biaya_lain),
        "Kembali Modal": format_rp(hasil["pengembalian_modal"]),
        "Pendapatan Bersih": format_rp(hasil["laba_bersih"]),
        "Bagian Sisa Mitra": format_rp(hasil["bagian_mitra_sisa"]),
        "Total Mitra": format_rp(hasil["total_diterima_mitra"]),
        "Total Petani": format_rp(hasil["total_diterima_petani"]),
        "Total DO": format_rp(hasil["total_diterima_do"]),
    })
    st.toast("Perhitungan ditambahkan ke riwayat sesi.", icon="✅")

with output_container:
    label_mode = " (Mode Aktif)" if st.session_state.fokus_ringkasan else ""
    st.markdown(
        f'<div class="card-title-bar"><span>📊 Ringkasan Hasil{label_mode}</span></div>',
        unsafe_allow_html=True,
    )

    if st.session_state.fokus_ringkasan:
        st.info(
            f"Menampilkan **Ringkasan Hasil** untuk **{meta_data['nama_mitra']}** — "
            f"Petani: **{meta_data['nama_petani']}** | Blok: **{meta_data['lokasi']}** | "
            f"Tipe: **{meta_data['tipe_tanam']}** ({luas_ha:g} Ha). "
            f"Klik **🧮 Data Kemitraan & Input** di atas untuk mengubah data."
        )

    st.markdown(
        f"""
        <div class="kpi-row">
            <div class="kpi-box kpi-box-mitra">
                <div class="kpi-icon">🤝</div>
                <div class="kpi-title">Total Diterima<br>Mitra</div>
                <div class="kpi-num">{format_rp(hasil["total_diterima_mitra"])}</div>
            </div>
            <div class="kpi-box kpi-box-petani">
                <div class="kpi-icon">👨‍🌾</div>
                <div class="kpi-title">Total Diterima<br>Petani</div>
                <div class="kpi-num">{format_rp(hasil["total_diterima_petani"])}</div>
            </div>
            <div class="kpi-box kpi-box-do">
                <div class="kpi-icon">📄</div>
                <div class="kpi-title">Total Diterima<br>DO</div>
                <div class="kpi-num">{format_rp(hasil["total_diterima_do"])}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="sub-title-bar">🥧 Rincian Komponen Perhitungan</div>', unsafe_allow_html=True)
    komponen_rows = [
        ("Pendapatan Kotor", format_rp(pendapatan_kotor)),
        (f"Total Modal Produksi ({tipe_tanam})", format_rp(modal)),
        (
            f"Fee Lahan ({persen_per_ha:g}%/ha × {luas_ha:g} ha = {hasil['total_persen_ha']:g}% dr Modal)",
            format_rp(hasil["fee_hektare"]),
        ),
        (
            f"Jatah DO ({persen_do_per_ha:g}%/ha × {luas_ha:g} ha = {hasil['total_persen_do']:g}% dr Kotor)",
            format_rp(hasil["bagian_do"]),
        ),
        ("Biaya Tambahan Operasional", format_rp(biaya_lain)),
        ("Pengembalian Modal Mitra", format_rp(hasil["pengembalian_modal"])),
        ("Sisa Modal Belum Kembali", format_rp(hasil["sisa_modal_belum_kembali"])),
        ("Pendapatan / Sisa Bersih", format_rp(hasil["laba_bersih"])),
        (f"Bagian Bagi Sisa Hasil ke Mitra ({porsi_mitra_sisa:g}% dr Bersih)", format_rp(hasil["bagian_mitra_sisa"])),
        (f"Bagian Sisa Hasil Petani ({100 - porsi_mitra_sisa:g}% dr Bersih)", format_rp(hasil["bagian_petani_sisa"])),
    ]
    tr_komponen = "".join(
        f"<tr><td>{nama}</td><td>{nilai}</td></tr>" for nama, nilai in komponen_rows
    )
    st.markdown(
        f"""
        <table class="tebu-table">
            <thead>
                <tr><th>Komponen</th><th>Nilai</th></tr>
            </thead>
            <tbody>{tr_komponen}</tbody>
        </table>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    sub_pos, sub_slip = st.columns([1, 1.08], gap="medium")

    with sub_pos:
        st.markdown(f'<div class="sub-title-bar">🌱 Rincian Pos Modal ({tipe_tanam})</div>', unsafe_allow_html=True)
        if rincian_modal:
            tr_pos = "".join(
                f"<tr><td>{pos}</td><td>{format_rp(nilai)}</td></tr>"
                for pos, nilai in rincian_modal.items()
            )
            st.markdown(
                f"""
                <table class="tebu-table">
                    <thead>
                        <tr><th>Pos Kegiatan</th><th>Biaya</th></tr>
                    </thead>
                    <tbody>{tr_pos}</tbody>
                </table>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.caption("Input menggunakan total modal langsung.")

    with sub_slip:
        st.markdown('<div class="sub-title-bar">🧾 Slip Teks (Siap Salin / Unduh)</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="slip-pre">{teks_slip}</div>', unsafe_allow_html=True)

        b_salin, b_unduh = st.columns(2)
        with b_salin:
            if st.button("📋 Salin", use_container_width=True):
                escaped = (
                    teks_slip.replace("\\", "\\\\")
                    .replace("`", "\\`")
                    .replace("$", "\\$")
                )
                components.html(
                    f"<script>navigator.clipboard.writeText(`{escaped}`);</script>",
                    height=0,
                )
                st.toast("Slip berhasil disalin!", icon="✅")
        with b_unduh:
            st.download_button(
                label="⬇️ Unduh PDF",
                data=pdf_bytes,
                file_name="rincian_dan_slip_bagi_hasil_tebu.pdf",
                mime="application/pdf",
                use_container_width=True,
            )

    st.markdown(
        """
        <div class="tebu-info">
            <div class="tebu-info-badge">💡</div>
            <div>
                <strong>Informasi</strong>
                <span>Fee per Ha = % × Total Modal Produksi; Jatah DO = % × Pendapatan Kotor; Bagian Bagi Sisa Hasil ke Mitra (%) = % × Pendapatan Bersih.</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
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