from datetime import datetime
import io
import math
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import folium
from folium.plugins import Geocoder
from streamlit_folium import st_folium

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
    page_title="Mitra Mandiri Rusman — Manajemen & Kalkulator Tebu",
    page_icon="🌾",
    layout="wide",
)

# ================= INISIALISASI STATE =================
if "riwayat" not in st.session_state:
    st.session_state.riwayat = []

if "tampil_semua_pos" not in st.session_state:
    st.session_state.tampil_semua_pos = True

if "menu_aktif" not in st.session_state:
    st.session_state.menu_aktif = "kalkulator"  # kalkulator | ringkasan | peta | lahan

if "daftar_lahan" not in st.session_state:
    st.session_state.daftar_lahan = [
        {
            "nama_blok": "Blok A1 - Bandar Agung",
            "petani": "Bapak Slamet",
            "varietas": "RGM 1010",
            "tipe": "PC (Plant Cane)",
            "status_lahan": "PC (Plant Cane)",
            "luas_ha": 2.5,
            "ph_tanah": 6.2,
            "drainase": "Baik",
            "irigasi": "Tadah Hujan",
            "lat": -4.8765,
            "lon": 105.2345,
            "poligon": [
                [-4.8758, 105.2338],
                [-4.8758, 105.2354],
                [-4.8772, 105.2353],
                [-4.8771, 105.2337],
            ],
            "catatan": "Pemupukan susulan 1 selesai, pertumbuhan vegetatif seragam.",
        },
        {
            "nama_blok": "Blok B2 - Terusan Nunyai",
            "petani": "Bapak Hendra",
            "varietas": "RGM 1010",
            "tipe": "RC (Ratoon Cane)",
            "status_lahan": "RC (Ratoon Cane)",
            "luas_ha": 1.75,
            "ph_tanah": 5.9,
            "drainase": "Sedang",
            "irigasi": "Sumur Bor",
            "lat": -4.8842,
            "lon": 105.2468,
            "poligon": [
                [-4.8836, 105.2460],
                [-4.8837, 105.2476],
                [-4.8849, 105.2475],
                [-4.8848, 105.2461],
            ],
            "catatan": "Ratoon ke-1, sedang persiapan klentek dan pengendalian gulma.",
        },
    ]

WARNA_STATUS = {
    "PC (Plant Cane)": "green",
    "RC (Ratoon Cane)": "blue",
    "Siap Panen": "orange",
    "Perlu Perawatan / Hama": "red",
}

HEX_STATUS = {
    "PC (Plant Cane)": "#2A7933",
    "RC (Ratoon Cane)": "#1D6FD6",
    "Siap Panen": "#E08A00",
    "Perlu Perawatan / Hama": "#C92A2A",
}


def parse_koordinat_petak(teks: str):
    """Membaca format 'lat, lon' dari Google Maps."""
    if not teks or "," not in teks:
        return None
    parts = [p.strip() for p in teks.split(",")[:2]]
    try:
        lat = float(parts[0])
        lon = float(parts[1])
    except ValueError:
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return lat, lon


def parse_poligon_keliling(teks: str):
    """Membaca banyak baris 'lat, lon' menjadi list [[lat, lon], ...]."""
    if not teks:
        return []
    pts = []
    for baris in teks.splitlines():
        baris = baris.strip()
        if not baris:
            continue
        parsed = parse_koordinat_petak(baris)
        if parsed is None:
            return None
        pts.append([parsed[0], parsed[1]])
    return pts


def hitung_luas_poligon_ha(pts) -> float:
    """Estimasi luas poligon (hektare) dengan proyeksi lokal meter + Shoelace."""
    if not pts or len(pts) < 3:
        return 0.0
    lat0 = sum(p[0] for p in pts) / len(pts)
    rad = math.radians(lat0)
    m_per_deg_lat = 111_132.92 - 559.82 * math.cos(2 * rad) + 1.175 * math.cos(4 * rad)
    m_per_deg_lon = 111_412.84 * math.cos(rad) - 93.5 * math.cos(3 * rad)

    coords = [((p[1] - pts[0][1]) * m_per_deg_lon, (p[0] - pts[0][0]) * m_per_deg_lat) for p in pts]
    area2 = 0.0
    n = len(coords)
    for i in range(n):
        x1, y1 = coords[i]
        x2, y2 = coords[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    luas_m2 = abs(area2) * 0.5
    return luas_m2 / 10_000.0


def centroid_poligon(pts):
    lat = sum(p[0] for p in pts) / len(pts)
    lon = sum(p[1] for p in pts) / len(pts)
    return lat, lon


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


# ================= CUSTOM CSS =================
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

# ================= HERO BANNER =================
st.markdown(
    f"""
    <div class="tebu-hero">
        <div class="tebu-hero-left">
            <div class="tebu-hero-icon">🌾</div>
            <div>
                <h1 class="tebu-hero-title">Manajemen &amp; Kalkulator Kemitraan Tebu</h1>
                <p class="tebu-hero-sub">Pantau peta kebun, kondisi lahan, dan hitung bagi hasil panen dengan akurat</p>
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

# ================= NAVIGASI 4 MENU UTAMA =================
nav1, nav2, nav3, nav4 = st.columns(4)
with nav1:
    if st.button(
        "🧮 Kalkulator",
        use_container_width=True,
        type="primary" if st.session_state.menu_aktif == "kalkulator" else "secondary",
    ):
        st.session_state.menu_aktif = "kalkulator"
        st.rerun()
with nav2:
    if st.button(
        "📊 Ringkasan Hasil",
        use_container_width=True,
        type="primary" if st.session_state.menu_aktif == "ringkasan" else "secondary",
    ):
        st.session_state.menu_aktif = "ringkasan"
        st.rerun()
with nav3:
    if st.button(
        "🗺️ Peta Kebun",
        use_container_width=True,
        type="primary" if st.session_state.menu_aktif == "peta" else "secondary",
    ):
        st.session_state.menu_aktif = "peta"
        st.rerun()
with nav4:
    if st.button(
        "🌱 Kondisi Lahan",
        use_container_width=True,
        type="primary" if st.session_state.menu_aktif == "lahan" else "secondary",
    ):
        st.session_state.menu_aktif = "lahan"
        st.rerun()

# ================= DATA DEFAULT KALKULATOR =================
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


# ==============================================================================
# HALAMAN 1 & 2: KALKULATOR & RINGKASAN HASIL
# ==============================================================================
if st.session_state.menu_aktif in ("kalkulator", "ringkasan"):
    if st.session_state.menu_aktif == "kalkulator":
        col_input, col_output = st.columns([1.08, 1.22], gap="large")
        input_container = col_input.container(border=True)
        output_container = col_output.container(border=True)
    else:
        output_container = st.container(border=True)
        input_container = None

    hitung_klik = False
    simpan_klik = False

    if input_container is not None:
        with input_container:
            st.markdown('<div class="card-title-bar">🌿 Data Kemitraan &amp; Input</div>', unsafe_allow_html=True)

            st.markdown('<div class="sub-title-bar">📍 Tarik Otomatis dari Data Kebun</div>', unsafe_allow_html=True)
            opsi_lahan = ["-- Input Manual --"] + [l["nama_blok"] for l in st.session_state.daftar_lahan]
            pilih_blok = st.selectbox(
                "Pilih Blok Kebun (Otomatis isi Petani, Lokasi, Tipe & Luas)",
                options=opsi_lahan,
                label_visibility="collapsed",
                key="select_blok_auto",
            )
            if pilih_blok != "-- Input Manual --":
                data_terpilih = next(
                    (l for l in st.session_state.daftar_lahan if l["nama_blok"] == pilih_blok), None
                )
                if data_terpilih and st.session_state.get("last_blok_auto") != pilih_blok:
                    st.session_state["inp_nama_petani"] = data_terpilih["petani"]
                    st.session_state["inp_lokasi"] = data_terpilih["nama_blok"]
                    st.session_state["inp_tipe_tanam"] = data_terpilih["tipe"]
                    st.session_state["inp_luas_ha"] = float(data_terpilih["luas_ha"])
                    st.session_state["last_blok_auto"] = pilih_blok
                    st.rerun()
            else:
                st.session_state["last_blok_auto"] = "-- Input Manual --"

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
        st.session_state.menu_aktif = "ringkasan"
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
        label_mode = " (Mode Aktif)" if st.session_state.menu_aktif == "ringkasan" else ""
        st.markdown(
            f'<div class="card-title-bar"><span>📊 Ringkasan Hasil{label_mode}</span></div>',
            unsafe_allow_html=True,
        )

        if st.session_state.menu_aktif == "ringkasan":
            st.info(
                f"Menampilkan **Ringkasan Hasil** untuk **{meta_data['nama_mitra']}** — "
                f"Petani: **{meta_data['nama_petani']}** | Blok: **{meta_data['lokasi']}** | "
                f"Tipe: **{meta_data['tipe_tanam']}** ({luas_ha:g} Ha). "
                f"Klik **🧮 Kalkulator** di atas untuk mengubah data."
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
        st.dataframe(df_riwayat, use_container_width=True)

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


# ==============================================================================
# HALAMAN 3: PETA KEBUN (GIS + POLIGON KELILING LAHAN + PENCARIAN)
# ==============================================================================
elif st.session_state.menu_aktif == "peta":
    with st.container(border=True):
        st.markdown('<div class="card-title-bar">🗺️ Peta Keliling &amp; Sebaran Kebun Mitra</div>', unsafe_allow_html=True)

        total_luas = sum(l["luas_ha"] for l in st.session_state.daftar_lahan)
        k1, k2, k3 = st.columns(3)
        k1.metric("Total Blok Terdata", f"{len(st.session_state.daftar_lahan)} Blok")
        k2.metric("Total Luas Kebun", f"{total_luas:.2f} Ha")
        k3.metric(
            "Siap Panen / Perawatan",
            f"{sum(1 for l in st.session_state.daftar_lahan if l['status_lahan'] in ('Siap Panen', 'Perlu Perawatan / Hama'))} Blok",
        )

        center_lat = st.session_state.daftar_lahan[0]["lat"] if st.session_state.daftar_lahan else -4.8765
        center_lon = st.session_state.daftar_lahan[0]["lon"] if st.session_state.daftar_lahan else 105.2345

        peta = folium.Map(location=[center_lat, center_lon], zoom_start=14, tiles=None)
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            attr="Esri",
            name="Peta Satelit",
        ).add_to(peta)
        folium.TileLayer("OpenStreetMap", name="Peta Jalan").add_to(peta)
        folium.LayerControl().add_to(peta)

        Geocoder(
            collapsed=False,
            position="topright",
            add_marker=True,
            placeholder="Cari desa / kecamatan / jalan...",
        ).add_to(peta)

        bounds = []
        for lahan in st.session_state.daftar_lahan:
            warna_hex = HEX_STATUS.get(lahan["status_lahan"], "#2A7933")
            poligon = lahan.get("poligon") or []
            luas_poly = hitung_luas_poligon_ha(poligon)

            popup_html = f"""
            <div style="font-family:sans-serif; font-size:12px;">
                <b>{lahan['nama_blok']}</b><br>
                Petani: {lahan['petani']}<br>
                Varietas: {lahan['varietas']} ({lahan['tipe']})<br>
                Status: {lahan['status_lahan']}<br>
                Luas Tercatat: {lahan['luas_ha']} Ha"
                {f"<br>Estimasi Keliling: {luas_poly:.2f} Ha" if luas_poly > 0 else ""}
                <br>Koordinat Pusat: {lahan['lat']:.6f}, {lahan['lon']:.6f}<br>
                pH Tanah: {lahan['ph_tanah']} | Drainase: {lahan['drainase']}<br>
                <i>{lahan['catatan']}</i>
            </div>
            """

            if len(poligon) >= 3:
                folium.Polygon(
                    locations=poligon,
                    color=warna_hex,
                    weight=3,
                    fill=True,
                    fill_color=warna_hex,
                    fill_opacity=0.28,
                    popup=folium.Popup(popup_html, max_width=300),
                    tooltip=f"{lahan['nama_blok']} ({lahan['luas_ha']} Ha)",
                ).add_to(peta)
                bounds.extend(poligon)
            else:
                bounds.append([lahan["lat"], lahan["lon"]])

            folium.Marker(
                location=[lahan["lat"], lahan["lon"]],
                popup=folium.Popup(popup_html, max_width=300),
                tooltip=f"{lahan['nama_blok']} ({lahan['luas_ha']} Ha)",
                icon=folium.Icon(color=WARNA_STATUS.get(lahan["status_lahan"], "green"), icon="leaf"),
            ).add_to(peta)

        if bounds:
            peta.fit_bounds(bounds, padding=(20, 20))

        st_folium(peta, width=None, height=520, use_container_width=True)
        st.caption("Garis batas keliling mengikuti status: 🟢 Hijau = PC | 🔵 Biru = RC | 🟠 Oranye = Siap Panen | 🔴 Merah = Perlu Perawatan / Hama")


# ==============================================================================
# HALAMAN 4: KONDISI & PROFIL LAHAN
# ==============================================================================
elif st.session_state.menu_aktif == "lahan":
    with st.container(border=True):
        st.markdown('<div class="card-title-bar">🌱 Profil &amp; Kondisi Lahan Mitra</div>', unsafe_allow_html=True)

        if st.session_state.daftar_lahan:
            df_lahan = pd.DataFrame(
                [
                    {
                        "Nama Blok": l["nama_blok"],
                        "Petani": l["petani"],
                        "Varietas": l["varietas"],
                        "Tipe Tanam": l["tipe"],
                        "Status Peta": l["status_lahan"],
                        "Luas (Ha)": l["luas_ha"],
                        "Titik Keliling": len(l.get("poligon") or []),
                        "Koordinat Pusat": f"{l['lat']:.6f}, {l['lon']:.6f}",
                        "pH Tanah": l["ph_tanah"],
                        "Drainase": l["drainase"],
                        "Irigasi": l["irigasi"],
                        "Catatan Lapangan": l["catatan"],
                    }
                    for l in st.session_state.daftar_lahan
                ]
            )
            st.dataframe(df_lahan, use_container_width=True, hide_index=True)

        st.divider()
        st.markdown('<div class="sub-title-bar">➕ Tambah Data Kebun Baru (Termasuk Batas Keliling)</div>', unsafe_allow_html=True)

        with st.expander("🖱️ Opsional: Kumpulkan Titik Keliling dengan Klik di Peta"):
            if "draft_poligon" not in st.session_state:
                st.session_state.draft_poligon = []
            if "peta_center" not in st.session_state:
                base = st.session_state.daftar_lahan[0] if st.session_state.daftar_lahan else {"lat": -4.8765, "lon": 105.2345}
                st.session_state.peta_center = [base["lat"], base["lon"]]
            if "peta_zoom" not in st.session_state:
                st.session_state.peta_zoom = 14

            loncat_col, btn_col = st.columns([3.2, 1])
            loncat_teks = loncat_col.text_input(
                "Loncat ke Koordinat (opsional, tempel 'lat, lon' dari Google Maps)",
                placeholder="Contoh: -5.382145, 105.254312",
                key="inp_loncat_coord",
            )
            if btn_col.button("🎯 Geser Peta", use_container_width=True):
                parsed_jump = parse_koordinat_petak(loncat_teks)
                if parsed_jump is None:
                    st.warning("Format tidak valid. Gunakan: -5.382145, 105.254312")
                else:
                    st.session_state.peta_center = [parsed_jump[0], parsed_jump[1]]
                    st.session_state.peta_zoom = 16
                    st.rerun()

            center_lat, center_lon = st.session_state.peta_center
            peta_pilih = folium.Map(
                location=[center_lat, center_lon],
                zoom_start=st.session_state.peta_zoom,
                tiles=None,
            )
            folium.TileLayer(
                tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                attr="Esri",
                name="Peta Satelit",
            ).add_to(peta_pilih)
            folium.TileLayer("OpenStreetMap", name="Peta Jalan").add_to(peta_pilih)
            folium.LayerControl().add_to(peta_pilih)

            Geocoder(
                collapsed=False,
                position="topright",
                add_marker=False,
                placeholder="Cari desa / kecamatan / jalan...",
            ).add_to(peta_pilih)

            for idx, pt in enumerate(st.session_state.draft_poligon, start=1):
                folium.CircleMarker(
                    location=pt,
                    radius=6,
                    color="#F6C834",
                    fill=True,
                    fill_opacity=1,
                    tooltip=f"Titik {idx}",
                ).add_to(peta_pilih)
            if len(st.session_state.draft_poligon) >= 2:
                folium.PolyLine(st.session_state.draft_poligon, color="#F6C834", weight=3).add_to(peta_pilih)
            if len(st.session_state.draft_poligon) >= 3:
                folium.Polygon(st.session_state.draft_poligon, color="#2A7933", fill=True, fill_opacity=0.25).add_to(peta_pilih)

            klik_data = st_folium(peta_pilih, width=None, height=360, use_container_width=True, key="peta_pilih_poly")
            if klik_data and klik_data.get("last_clicked"):
                pt_baru = [round(klik_data["last_clicked"]["lat"], 6), round(klik_data["last_clicked"]["lng"], 6)]
                if not st.session_state.draft_poligon or st.session_state.draft_poligon[-1] != pt_baru:
                    st.session_state.draft_poligon.append(pt_baru)
                    st.rerun()

            b1, b2, b3 = st.columns(3)
            if b1.button("↩️ Hapus Titik Terakhir", use_container_width=True) and st.session_state.draft_poligon:
                st.session_state.draft_poligon.pop()
                st.rerun()
            if b2.button("🗑️ Reset Titik", use_container_width=True):
                st.session_state.draft_poligon = []
                st.rerun()
            if b3.button("✅ Terapkan ke Form", type="primary", use_container_width=True) and st.session_state.draft_poligon:
                pts = st.session_state.draft_poligon
                st.session_state["f_poligon_teks"] = "\n".join(f"{p[0]:.6f}, {p[1]:.6f}" for p in pts)
                clat, clon = centroid_poligon(pts)
                st.session_state["f_koordinat_petak"] = f"{clat:.6f}, {clon:.6f}"
                if len(pts) >= 3:
                    st.session_state["f_luas_draft"] = round(hitung_luas_poligon_ha(pts), 2)
                st.toast("Titik keliling diterapkan ke form di bawah.", icon="✅")
                st.rerun()

        with st.form("form_tambah_lahan", clear_on_submit=True):
            c1, c2 = st.columns(2)
            f_blok = c1.text_input("Nama Blok / Lokasi", placeholder="Contoh: Blok C1 - Terbanggi")
            f_petani = c2.text_input("Nama Petani / Pemilik Lahan", placeholder="Contoh: Bapak Budi")
            f_varietas = c1.text_input("Varietas Tebu", value="RGM 1010")
            f_tipe = c2.selectbox("Tipe Tanam (untuk Kalkulator)", ["PC (Plant Cane)", "RC (Ratoon Cane)"])
            f_status = c1.selectbox("Status di Peta", list(WARNA_STATUS.keys()))
            f_luas = c2.number_input(
                "Luas Lahan (Ha)",
                min_value=0.01,
                value=float(st.session_state.get("f_luas_draft", 1.0)),
                step=0.05,
            )
            f_ph = c1.number_input("pH Tanah", min_value=3.0, max_value=9.0, value=6.0, step=0.1)
            f_drainase = c2.selectbox("Kondisi Drainase", ["Baik", "Sedang", "Tergenang / Buruk"])
            f_irigasi = c1.selectbox("Sumber Air / Irigasi", ["Tadah Hujan", "Sumur Bor", "Irigasi Teknis"])
            f_koordinat = c2.text_input(
                "Koordinat Pusat Petak Lahan",
                value=st.session_state.get("f_koordinat_petak", "-4.876500, 105.234500"),
                help="Otomatis terisi dari titik keliling atau tempel 'lat, lon' dari Google Maps.",
            )
            f_poligon_teks = st.text_area(
                "Titik Keliling Lahan (1 baris = 1 koordinat, minimal 3 titik untuk poligon)",
                value=st.session_state.get("f_poligon_teks", ""),
                placeholder="-4.8758, 105.2338\n-4.8758, 105.2354\n-4.8772, 105.2353\n-4.8771, 105.2337",
                height=110,
            )
            f_catatan = st.text_area("Catatan Kondisi Lahan / Hama / Pemupukan")

            if st.form_submit_button("Simpan Data Lahan", type="primary", use_container_width=True):
                parsed_center = parse_koordinat_petak(f_koordinat)
                parsed_poly = parse_poligon_keliling(f_poligon_teks)

                if not f_blok.strip() or not f_petani.strip():
                    st.warning("Nama Blok dan Nama Petani wajib diisi.")
                elif parsed_poly is None:
                    st.error("Ada baris Titik Keliling Lahan yang tidak valid. Gunakan format: -4.876500, 105.234500")
                elif parsed_center is None and len(parsed_poly) < 3:
                    st.error("Isi Koordinat Pusat yang valid atau minimal 3 titik keliling lahan.")
                else:
                    if parsed_poly and parsed_center is None:
                        f_lat, f_lon = centroid_poligon(parsed_poly)
                    else:
                        f_lat, f_lon = parsed_center

                    st.session_state.daftar_lahan.append({
                        "nama_blok": f_blok.strip(),
                        "petani": f_petani.strip(),
                        "varietas": f_varietas.strip() or "RGM 1010",
                        "tipe": f_tipe,
                        "status_lahan": f_status,
                        "luas_ha": f_luas,
                        "ph_tanah": f_ph,
                        "drainase": f_drainase,
                        "irigasi": f_irigasi,
                        "lat": f_lat,
                        "lon": f_lon,
                        "poligon": parsed_poly,
                        "catatan": f_catatan.strip() or "-",
                    })
                    st.session_state.pop("f_koordinat_petak", None)
                    st.session_state.pop("f_poligon_teks", None)
                    st.session_state.pop("f_luas_draft", None)
                    st.session_state.draft_poligon = []
                    st.success(f"Data **{f_blok}** berhasil disimpan lengkap dengan batas kelilingnya!")
                    st.rerun()
