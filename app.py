from datetime import date, datetime, timedelta
import html
import io
import json
import math
from pathlib import Path
import requests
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
DATA_FILE = Path(__file__).resolve().parent / "data_mitra_tebu.json"

st.set_page_config(
    page_title="Mitra Tebu Rusman",
    page_icon="🌾",
    layout="wide",
)

WARNA_STATUS_TEBU = {
    "PC (Plant Cane)": "green",
    "RC (Ratoon Cane)": "blue",
    "Mendekati Panen": "darkorange",
    "Siap Panen": "orange",
    "Perlu Perawatan / Hama": "red",
}

HEX_STATUS_TEBU = {
    "PC (Plant Cane)": "#2A7933",
    "RC (Ratoon Cane)": "#1D6FD6",
    "Mendekati Panen": "#D97706",
    "Siap Panen": "#B45309",
    "Perlu Perawatan / Hama": "#C92A2A",
}

WARNA_STATUS_NON_TEBU = {
    "Hortikultura / Sayur": "green",
    "Tanaman Pangan": "darkgreen",
    "Perkebunan / Pohon": "orange",
    "Perlu Perawatan": "red",
}

HEX_STATUS_NON_TEBU = {
    "Hortikultura / Sayur": "#2E7D32",
    "Tanaman Pangan": "#558B2F",
    "Perkebunan / Pohon": "#EF6C00",
    "Perlu Perawatan": "#C62828",
}

DEFAULT_LAHAN_TEBU = []
DEFAULT_LAHAN_NON_TEBU = []

TEMPLATE_JADWAL_TEBU = [
    ("Bajak & Olah Tanah", -21),
    ("Tanam / Kepras", 0),
    ("Pengendalian Gulma Awal", 21),
    ("Pemupukan Dasar / NPK 1", 35),
    ("Pemantauan & Pengendalian Hama", 60),
    ("Pemupukan Lanjutan / Urea", 75),
    ("Pengendalian Gulma Lanjutan", 95),
    ("Evaluasi Masak / Panen", 330),
]


def url_google_maps(lat: float, lon: float) -> str:
    return f"https://www.google.com/maps?q={lat:.6f},{lon:.6f}"


def info_umur_tanam(tgl_str: str, target_bulan: int = 11):
    try:
        tgl = date.fromisoformat(str(tgl_str))
    except Exception:
        return 0, 0.0, "-"
    hari = max(0, (date.today() - tgl).days)
    bulan = hari / 30.4375
    est_panen_hari = int(round(max(1, target_bulan) * 30.4375))
    tgl_panen = tgl + timedelta(days=est_panen_hari)
    return hari, bulan, tgl_panen.strftime("%Y-%m-%d")


def buat_jadwal_default(tgl_str: str, target_bulan: int = 11):
    try:
        tgl_dasar = date.fromisoformat(str(tgl_str))
    except Exception:
        tgl_dasar = date.today()

    tpl = list(TEMPLATE_JADWAL_TEBU)
    hari_panen = int(round(max(1, target_bulan) * 30.4375))
    tpl[-1] = ("Evaluasi Masak / Panen", hari_panen)

    jadwal = []
    for kegiatan, offset_hari in tpl:
        tgl_jadwal = tgl_dasar + timedelta(days=int(offset_hari))
        jadwal.append({
            "kegiatan": kegiatan,
            "offset_hari": int(offset_hari),
            "tanggal": tgl_jadwal.isoformat(),
            "selesai": False,
            "catatan": "",
        })
    return jadwal


def pastikan_jadwal_item(item: dict):
    tgl_str = str(item.get("tanggal_tanam") or date.today().isoformat())
    target_bln = int(item.get("target_panen_bulan", 11))
    try:
        tgl_dasar = date.fromisoformat(tgl_str)
    except Exception:
        tgl_dasar = date.today()

    jadwal = item.get("jadwal_kegiatan")
    if not isinstance(jadwal, list) or not jadwal:
        jadwal = buat_jadwal_default(tgl_dasar.isoformat(), target_bulan=target_bln)
    else:
        for row in jadwal:
            offset = int(row.get("offset_hari", 0))
            if not row.get("tanggal"):
                row["tanggal"] = (tgl_dasar + timedelta(days=offset)).isoformat()
            row["selesai"] = bool(row.get("selesai", False))
            row["catatan"] = str(row.get("catatan", ""))
    item["jadwal_kegiatan"] = jadwal
    return jadwal


def ringkasan_jadwal_berikutnya(item: dict):
    jadwal = pastikan_jadwal_item(item)
    hari_ini = date.today()
    belum = []
    for r in jadwal:
        if r.get("selesai"):
            continue
        try:
            tgl_j = date.fromisoformat(str(r.get("tanggal")))
            selisih = (tgl_j - hari_ini).days
        except Exception:
            selisih = 9999
        belum.append((selisih, r))
    belum.sort(key=lambda x: x[0])
    if not belum:
        return "Semua jadwal selesai", None
    selisih, r = belum[0]
    if selisih < 0:
        label = f"{r['kegiatan']} (Telat {abs(selisih)} hr)"
    elif selisih == 0:
        label = f"{r['kegiatan']} (Hari ini)"
    else:
        label = f"{r['kegiatan']} (H-{selisih})"
    return label, selisih


def status_efektif_tebu(item: dict):
    status_awal = item.get("status_lahan") or "PC (Plant Cane)"
    tgl_str = str(item.get("tanggal_tanam") or date.today().isoformat())
    target_bln = int(item.get("target_panen_bulan", 11))
    _, umur_bulan, est_panen_str = info_umur_tanam(tgl_str, target_bln)

    try:
        tgl_panen = date.fromisoformat(est_panen_str)
        sisa_hari = (tgl_panen - date.today()).days
    except Exception:
        sisa_hari = 9999

    if status_awal == "Perlu Perawatan / Hama":
        return {
            "status": status_awal,
            "sisa_hari": sisa_hari,
            "est_panen": est_panen_str,
            "umur_bulan": umur_bulan,
            "prioritas_panen": sisa_hari,
        }

    if sisa_hari <= 0:
        status_ef = "Siap Panen"
    elif sisa_hari <= 30:
        status_ef = "Mendekati Panen"
    else:
        status_ef = status_awal

    return {
        "status": status_ef,
        "sisa_hari": sisa_hari,
        "est_panen": est_panen_str,
        "umur_bulan": umur_bulan,
        "prioritas_panen": sisa_hari,
    }


def ambil_drive_sync_url() -> str:
    try:
        return str(st.secrets.get("DRIVE_SYNC_URL", "")).strip()
    except Exception:
        return ""


def muat_data_lokal():
    if DATA_FILE.exists():
        try:
            raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            tebu = list(raw.get("lahan_tebu", []))
            non = list(raw.get("lahan_non_tebu", []))
            for x in tebu:
                pastikan_jadwal_item(x)
            return tebu, non
        except Exception:
            pass
    return [], []


def muat_dari_drive():
    url = ambil_drive_sync_url()
    if not url:
        return None
    try:
        resp = requests.get(url, timeout=20)
        if not resp.ok:
            return None
        raw = resp.json()
        if not isinstance(raw, dict) or raw.get("ok") is False:
            return None
        if "lahan_tebu" in raw or "lahan_non_tebu" in raw:
            tebu = list(raw.get("lahan_tebu", []))
            non = list(raw.get("lahan_non_tebu", []))
            for x in tebu:
                pastikan_jadwal_item(x)
            return tebu, non
    except Exception:
        pass
    return None


def muat_data_awal():
    lokal_tebu, lokal_non = muat_data_lokal()
    drive_data = muat_dari_drive()
    if drive_data is not None:
        drive_tebu, drive_non = drive_data
        if drive_tebu or drive_non or not (lokal_tebu or lokal_non):
            return drive_tebu, drive_non
    return lokal_tebu, lokal_non


def simpan_data_persisten(lahan_tebu, lahan_non_tebu):
    try:
        payload = {"lahan_tebu": lahan_tebu, "lahan_non_tebu": lahan_non_tebu}
        DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def sinkron_ke_drive(lahan_tebu, lahan_non_tebu):
    url = ambil_drive_sync_url()
    if not url:
        return False, "DRIVE_SYNC_URL belum diisi di .streamlit/secrets.toml atau Secrets Streamlit Cloud."
    payload = {
        "app": "Mitra Tebu Rusman",
        "updated_at": datetime.now().isoformat(),
        "lahan_tebu": lahan_tebu,
        "lahan_non_tebu": lahan_non_tebu,
    }
    try:
        resp = requests.post(url, json=payload, timeout=25)
        ringkas = resp.text.strip().replace("\n", " ")[:200]
        if resp.ok:
            return True, f"Tersinkron ke Google Drive (HTTP {resp.status_code}): {ringkas}"
        return False, f"Gagal sync Drive (HTTP {resp.status_code}): {ringkas}"
    except Exception as exc:
        return False, f"Gagal sync ke Google Drive: {exc}"


def parse_koordinat_petak(teks: str):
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


def estimasi_petakan_persegi(lat: float, lon: float, luas_ha: float):
    luas_m2 = max(100.0, float(luas_ha or 0.5) * 10_000.0)
    sisi = math.sqrt(luas_m2)
    rad = math.radians(lat)
    dlat = (sisi * 0.5) / 111_132.92
    dlon = (sisi * 0.5) / max(1.0, 111_412.84 * math.cos(rad))
    return [
        [lat - dlat, lon - dlon],
        [lat - dlat, lon + dlon],
        [lat + dlat, lon + dlon],
        [lat + dlat, lon - dlon],
    ]


def hitung_luas_poligon_ha(pts) -> float:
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
    return (abs(area2) * 0.5) / 10_000.0


def centroid_poligon(pts):
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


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


def _badge_kategori(kategori: str) -> str:
    k = (kategori or "").lower()
    if "pohon" in k or "perkebunan" in k:
        cls = "badge-pohon"
    elif "hortikultura" in k or "sayur" in k:
        cls = "badge-sayur"
    elif "pangan" in k:
        cls = "badge-pangan"
    else:
        cls = "badge-rawat"
    return f"<span class='badge-kat {cls}'>{html.escape(kategori or '-')}</span>"


def _badge_status_tebu(status: str, sisa_hari=None) -> str:
    s = (status or "").lower()
    if "pc" in s:
        cls = "badge-sayur"
    elif "rc" in s:
        cls = "badge-rc"
    elif "mendekati panen" in s:
        cls = "badge-dekat-panen"
    elif "siap panen" in s:
        cls = "badge-pohon"
    else:
        cls = "badge-rawat"
    label = status or "-"
    if status == "Mendekati Panen" and sisa_hari is not None:
        label = f"{label} (H-{sisa_hari})"
    elif status == "Siap Panen" and sisa_hari is not None and sisa_hari < 0:
        label = f"{label} (+{abs(sisa_hari)} hr)"
    return f"<span class='badge-kat {cls}'>{html.escape(label)}</span>"


def render_tabel_non_tebu_cantik(items):
    rows_html = []
    for i, x in enumerate(items, start=1):
        maps_url = html.escape(url_google_maps(x["lat"], x["lon"]))
        catatan = x.get("catatan") or "-"
        catatan_html = "<span style='color:#8FA195;'>—</span>" if catatan == "-" else html.escape(catatan)
        rows_html.append(
            "<tr>"
            f"<td style='color:#6B7F72;font-weight:700;'>{i}</td>"
            f"<td><strong>{html.escape(x['nama_blok'])}</strong></td>"
            f"<td>{html.escape(x['jenis_tanaman'])}</td>"
            f"<td>{_badge_kategori(x.get('kategori', ''))}</td>"
            f"<td>{html.escape(x.get('lokasi', '-'))}</td>"
            f"<td><span class='pill-luas'>{float(x['luas_ha']):.2f} Ha</span></td>"
            f"<td>💧 {html.escape(x.get('sistem_air', '-'))}</td>"
            f"<td><a class='btn-maps-pill' href='{maps_url}' target='_blank'>📍 Buka Maps</a></td>"
            f"<td>{catatan_html}</td>"
            "</tr>"
        )
    table_html = (
        "<div class='lahan-table-wrap'><table class='lahan-table'>"
        "<thead><tr>"
        "<th>#</th><th>Nama Petak</th><th>Jenis Tanaman</th><th>Kategori</th>"
        "<th>Lokasi</th><th>Luas</th><th>Sistem Air</th><th>Google Maps</th><th>Catatan</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def render_tabel_tebu_cantik(items):
    urutan_panen = sorted(
        enumerate(items),
        key=lambda pair: status_efektif_tebu(pair[1])["prioritas_panen"],
    )
    rank_map = {orig_idx: rank for rank, (orig_idx, _) in enumerate(urutan_panen, start=1)}

    rows_html = []
    for i, x in enumerate(items, start=1):
        info = status_efektif_tebu(x)
        hari, bln, est_panen = info_umur_tanam(x.get("tanggal_tanam", ""), int(x.get("target_panen_bulan", 11)))
        maps_url = html.escape(url_google_maps(x["lat"], x["lon"]))
        catatan = x.get("catatan") or "-"
        catatan_html = "<span style='color:#8FA195;'>—</span>" if catatan == "-" else html.escape(catatan)
        jadwal_label, _ = ringkasan_jadwal_berikutnya(x)
        rank_panen = rank_map[i - 1]
        rows_html.append(
            "<tr>"
            f"<td style='color:#6B7F72;font-weight:700;'>{i}</td>"
            f"<td><span class='pill-rank'>#{rank_panen}</span></td>"
            f"<td><strong>{html.escape(x['nama_blok'])}</strong></td>"
            f"<td>{html.escape(x.get('petani', '-'))}</td>"
            f"<td>{html.escape(x.get('varietas', '-'))}</td>"
            f"<td>{html.escape(x.get('tipe', '-'))}</td>"
            f"<td>{html.escape(str(x.get('tanggal_tanam', '-')))}</td>"
            f"<td><span class='pill-umur'>{bln:.1f} bln ({hari} hr)</span></td>"
            f"<td>{html.escape(est_panen)}</td>"
            f"<td><span class='pill-luas'>{float(x['luas_ha']):.2f} Ha</span></td>"
            f"<td>{_badge_status_tebu(info['status'], info['sisa_hari'])}</td>"
            f"<td><span class='pill-umur'>{html.escape(jadwal_label)}</span></td>"
            f"<td><a class='btn-maps-pill' href='{maps_url}' target='_blank'>📍 Buka Maps</a></td>"
            f"<td>{catatan_html}</td>"
            "</tr>"
        )
    table_html = (
        "<div class='lahan-table-wrap'><table class='lahan-table'>"
        "<thead><tr>"
        "<th>#</th><th>Urutan Panen</th><th>Nama Blok</th><th>Petani</th><th>Varietas</th><th>Tipe</th>"
        "<th>Tgl Tanam</th><th>Umur</th><th>Est. Panen</th><th>Luas</th>"
        "<th>Status</th><th>Jadwal Berikutnya</th><th>Google Maps</th><th>Catatan</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def render_peta_keliling(items, hex_map, marker_map, key_suffix, height=440, popup_builder=None, is_tebu=False):
    fokus_key = f"fokus_peta_{key_suffix}"
    opsi_fokus = ["Semua Blok (Auto-Fit)"] + [x["nama_blok"] for x in items]
    pilih_fokus = st.selectbox("Fokus Petakan", opsi_fokus, key=fokus_key)

    target = next((x for x in items if x["nama_blok"] == pilih_fokus), None)
    default_lat = target["lat"] if target else (items[0]["lat"] if items else -4.8765)
    default_lon = target["lon"] if target else (items[0]["lon"] if items else 105.2345)
    zoom_awal = 17 if target else 15

    peta = folium.Map(location=[default_lat, default_lon], zoom_start=zoom_awal, tiles=None)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri Satellite",
        name="Satelit (Default)",
        show=True,
    ).add_to(peta)
    folium.TileLayer("OpenStreetMap", name="Peta Jalan", show=False).add_to(peta)
    folium.LayerControl().add_to(peta)
    Geocoder(
        collapsed=False,
        position="topright",
        add_marker=True,
        placeholder="Cari desa / kecamatan / jalan...",
    ).add_to(peta)

    bounds = []
    for item in items:
        if is_tebu:
            status_key = status_efektif_tebu(item)["status"]
        else:
            status_key = item.get("status_lahan") or item.get("kategori") or ""
        warna_hex = hex_map.get(status_key, "#2A7933")
        warna_pin = marker_map.get(status_key, "green")
        poligon_asli = item.get("poligon") or []
        poligon_tampil = (
            poligon_asli
            if len(poligon_asli) >= 3
            else estimasi_petakan_persegi(item["lat"], item["lon"], item.get("luas_ha", 0.5))
        )
        popup_html = popup_builder(item) if popup_builder else f"<b>{item['nama_blok']}</b>"

        folium.Polygon(
            locations=poligon_tampil,
            color=warna_hex,
            weight=3,
            fill=True,
            fill_color=warna_hex,
            fill_opacity=0.35,
            popup=folium.Popup(popup_html, max_width=320),
            tooltip=f"{item['nama_blok']} ({item['luas_ha']} Ha)",
        ).add_to(peta)

        folium.Marker(
            location=[item["lat"], item["lon"]],
            popup=folium.Popup(popup_html, max_width=320),
            tooltip=f"{item['nama_blok']} ({item['luas_ha']} Ha)",
            icon=folium.Icon(color=warna_pin, icon="leaf"),
        ).add_to(peta)

        if target is None:
            bounds.extend(poligon_tampil)

    if target is None and bounds:
        peta.fit_bounds(bounds, padding=(25, 25))

    st_folium(peta, width=None, height=height, use_container_width=True, key=f"map_{key_suffix}")


def render_picker_poligon(prefix_key, default_center, items_ref):
    draft_key = f"draft_poly_{prefix_key}"
    center_key = f"center_{prefix_key}"
    zoom_key = f"zoom_{prefix_key}"

    if draft_key not in st.session_state:
        st.session_state[draft_key] = []
    if center_key not in st.session_state:
        st.session_state[center_key] = list(default_center)
    if zoom_key not in st.session_state:
        st.session_state[zoom_key] = 16

    if items_ref:
        opsi_fokus = ["-- Gunakan Posisi Saat Ini --"] + [x["nama_blok"] for x in items_ref]
        pilih_fokus = st.selectbox("Fokuskan Peta ke Blok", opsi_fokus, key=f"fokus_{prefix_key}")
        if pilih_fokus != "-- Gunakan Posisi Saat Ini --":
            target = next((x for x in items_ref if x["nama_blok"] == pilih_fokus), None)
            if target:
                st.session_state[center_key] = [target["lat"], target["lon"]]
                st.session_state[zoom_key] = 17

    loncat_col, btn_col = st.columns([3.2, 1])
    loncat_teks = loncat_col.text_input(
        "Loncat ke Koordinat (tempel 'lat, lon' dari Google Maps)",
        placeholder="Contoh: -5.382145, 105.254312",
        key=f"loncat_{prefix_key}",
    )
    if btn_col.button("🎯 Geser Peta", key=f"btn_geser_{prefix_key}", use_container_width=True):
        parsed_jump = parse_koordinat_petak(loncat_teks)
        if parsed_jump is None:
            st.warning("Format tidak valid. Gunakan: -5.382145, 105.254312")
        else:
            st.session_state[center_key] = [parsed_jump[0], parsed_jump[1]]
            st.session_state[zoom_key] = 17
            st.rerun()

    clat, clon = st.session_state[center_key]
    peta_pilih = folium.Map(location=[clat, clon], zoom_start=st.session_state[zoom_key], tiles=None)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri Satellite",
        name="Satelit (Default)",
        show=True,
    ).add_to(peta_pilih)
    folium.TileLayer("OpenStreetMap", name="Peta Jalan", show=False).add_to(peta_pilih)
    folium.LayerControl().add_to(peta_pilih)
    Geocoder(
        collapsed=False,
        position="topright",
        add_marker=False,
        placeholder="Cari desa / kecamatan / jalan...",
    ).add_to(peta_pilih)

    draft = st.session_state[draft_key]
    for idx, pt in enumerate(draft, start=1):
        folium.CircleMarker(location=pt, radius=6, color="#F6C834", fill=True, fill_opacity=1, tooltip=f"Titik {idx}").add_to(peta_pilih)
    if len(draft) >= 2:
        folium.PolyLine(draft, color="#F6C834", weight=3).add_to(peta_pilih)
    if len(draft) >= 3:
        folium.Polygon(draft, color="#2A7933", fill=True, fill_opacity=0.28).add_to(peta_pilih)

    klik_data = st_folium(peta_pilih, width=None, height=320, use_container_width=True, key=f"picker_{prefix_key}")
    if klik_data and klik_data.get("last_clicked"):
        pt_baru = [round(klik_data["last_clicked"]["lat"], 6), round(klik_data["last_clicked"]["lng"], 6)]
        if not draft or draft[-1] != pt_baru:
            draft.append(pt_baru)
            st.rerun()

    st.caption(f"Titik opsional terkumpul: **{len(draft)}** (boleh dikosongkan; otomatis jadi petakan dari luas).")

    b1, b2, b3 = st.columns(3)
    if b1.button("↩️ Hapus Titik", key=f"del_{prefix_key}", use_container_width=True) and draft:
        draft.pop()
        st.rerun()
    if b2.button("🗑️ Reset", key=f"rst_{prefix_key}", use_container_width=True):
        st.session_state[draft_key] = []
        st.rerun()
    if b3.button("✅ Terapkan ke Form", key=f"apply_{prefix_key}", type="primary", use_container_width=True) and draft:
        st.session_state[f"poly_txt_{prefix_key}"] = "\n".join(f"{p[0]:.6f}, {p[1]:.6f}" for p in draft)
        c_lat, c_lon = centroid_poligon(draft)
        st.session_state[f"coord_txt_{prefix_key}"] = f"{c_lat:.6f}, {c_lon:.6f}"
        if len(draft) >= 3:
            st.session_state[f"luas_draft_{prefix_key}"] = round(hitung_luas_poligon_ha(draft), 2)
        st.toast("Titik diterapkan ke form.", icon="✅")
        st.rerun()


def render_kelola_lahan(items, state_key: str, mode: str):
    if not items:
        return
    names = [x["nama_blok"] for x in items]
    judul_exp = (
        "✏️ Perbarui / 🗑️ Hapus Lahan & Jadwal Agronomi"
        if mode == "tebu"
        else "✏️ Perbarui / 🗑️ Hapus Lahan Tersimpan"
    )
    with st.expander(judul_exp, expanded=False):
        pilih = st.selectbox("Pilih Lahan", names, key=f"pilih_kelola_{mode}")
        idx = names.index(pilih)
        data = items[idx]
        jadwal = pastikan_jadwal_item(data) if mode == "tebu" else []

        with st.form(f"form_edit_{mode}"):
            c1, c2 = st.columns(2)
            e_nama = c1.text_input("Nama Blok / Petak", value=data["nama_blok"])
            e_luas = c2.number_input("Luas (Ha)", min_value=0.01, value=float(data.get("luas_ha", 0.5)), step=0.05)

            if mode == "tebu":
                e_petani = c1.text_input("Nama Petani", value=data.get("petani", "-"))
                e_var = c2.text_input("Varietas", value=data.get("varietas", "RGM 1010"))
                tipe_opts = ["PC (Plant Cane)", "RC (Ratoon Cane)"]
                e_tipe = c1.selectbox("Tipe Tanam", tipe_opts, index=tipe_opts.index(data["tipe"]) if data.get("tipe") in tipe_opts else 0)
                status_opts = list(WARNA_STATUS_TEBU.keys())
                e_status = c2.selectbox("Status Peta", status_opts, index=status_opts.index(data["status_lahan"]) if data.get("status_lahan") in status_opts else 0)
                try:
                    tgl_awal = date.fromisoformat(str(data.get("tanggal_tanam", date.today().isoformat())))
                except Exception:
                    tgl_awal = date.today()
                e_tgl = c1.date_input("Tanggal Tanam / Kepras", value=tgl_awal)
                e_target = c2.number_input("Target Umur Panen (Bulan)", min_value=6, max_value=18, value=int(data.get("target_panen_bulan", 11)), step=1)
            else:
                e_tanaman = c1.text_input("Jenis Tanaman", value=data.get("jenis_tanaman", "-"))
                kat_opts = list(WARNA_STATUS_NON_TEBU.keys())
                e_kat = c2.selectbox("Kategori", kat_opts, index=kat_opts.index(data["kategori"]) if data.get("kategori") in kat_opts else 0)
                e_lokasi = c1.text_input("Lokasi / Desa", value=data.get("lokasi", "-"))
                air_opts = ["Tadah Hujan", "Mulsa & Drip", "Sumur Bor", "Penyiraman Manual"]
                e_air = c2.selectbox("Sistem Air", air_opts, index=air_opts.index(data["sistem_air"]) if data.get("sistem_air") in air_opts else 0)
                e_tgl = None
                e_target = 11

            e_coord = st.text_input("Koordinat (lat, lon)", value=f"{data['lat']:.6f}, {data['lon']:.6f}")
            poly_awal = "\n".join(f"{p[0]:.6f}, {p[1]:.6f}" for p in (data.get("poligon") or []))
            e_poly = st.text_area("Titik Keliling (1 baris = lat, lon)", value=poly_awal, height=70)
            e_catatan = st.text_area("Catatan", value=data.get("catatan", "-"))

            jadwal_baru = []
            if mode == "tebu":
                st.markdown("**📅 Jadwal Agronomi Blok (Bajak, Tanam, Pemupukan, Gulma, Hama, Panen)**")
                regen_jadwal = st.checkbox("Sinkronkan ulang semua tanggal jadwal dari Tanggal Tanam & Offset baru", value=False)
                for j_idx, row in enumerate(jadwal):
                    jc1, jc2, jc3, jc4, jc5 = st.columns([2.6, 1.0, 1.5, 0.9, 2.0])
                    keg_val = jc1.text_input("Kegiatan", value=row.get("kegiatan", ""), key=f"keg_{mode}_{idx}_{j_idx}", label_visibility="collapsed")
                    off_val = jc2.number_input("Offset", value=int(row.get("offset_hari", 0)), step=1, key=f"off_{mode}_{idx}_{j_idx}", label_visibility="collapsed")
                    try:
                        tgl_j_def = date.fromisoformat(str(row.get("tanggal")))
                    except Exception:
                        tgl_j_def = e_tgl + timedelta(days=int(row.get("offset_hari", 0)))
                    if regen_jadwal:
                        tgl_j_def = e_tgl + timedelta(days=int(off_val))
                    tgl_j_val = jc3.date_input("Tanggal", value=tgl_j_def, key=f"tglj_{mode}_{idx}_{j_idx}", label_visibility="collapsed")
                    done_val = jc4.checkbox("Selesai", value=bool(row.get("selesai", False)), key=f"done_{mode}_{idx}_{j_idx}")
                    cat_j_val = jc5.text_input("Catatan", value=row.get("catatan", ""), placeholder="Catatan dosis/obat", key=f"catj_{mode}_{idx}_{j_idx}", label_visibility="collapsed")
                    jadwal_baru.append({
                        "kegiatan": keg_val.strip() or f"Kegiatan {j_idx+1}",
                        "offset_hari": int(off_val),
                        "tanggal": tgl_j_val.isoformat(),
                        "selesai": bool(done_val),
                        "catatan": cat_j_val.strip(),
                    })

            c_upd, c_del = st.columns(2)
            upd = c_upd.form_submit_button("💾 Perbarui Data", type="primary", use_container_width=True)
            hapus = c_del.form_submit_button("🗑️ Hapus Lahan Ini", use_container_width=True)

            if upd:
                parsed_c = parse_koordinat_petak(e_coord)
                parsed_p = parse_poligon_keliling(e_poly)
                if parsed_p is None or parsed_c is None:
                    st.error("Format koordinat atau titik keliling tidak valid.")
                else:
                    data["nama_blok"] = e_nama.strip() or data["nama_blok"]
                    data["luas_ha"] = e_luas
                    data["lat"], data["lon"] = parsed_c
                    data["poligon"] = parsed_p
                    data["catatan"] = e_catatan.strip() or "-"
                    if mode == "tebu":
                        data["petani"] = e_petani.strip() or "-"
                        data["varietas"] = e_var.strip() or "RGM 1010"
                        data["tipe"] = e_tipe
                        data["status_lahan"] = e_status
                        data["tanggal_tanam"] = e_tgl.isoformat()
                        data["target_panen_bulan"] = int(e_target)
                        data["jadwal_kegiatan"] = jadwal_baru
                    else:
                        data["jenis_tanaman"] = e_tanaman.strip() or "-"
                        data["kategori"] = e_kat
                        data["lokasi"] = e_lokasi.strip() or "-"
                        data["sistem_air"] = e_air

                    st.session_state[state_key] = items
                    simpan_data_persisten(st.session_state.lahan_tebu, st.session_state.lahan_non_tebu)
                    st.success("Data lahan diperbarui.")
                    st.rerun()

            if hapus:
                items.pop(idx)
                st.session_state[state_key] = items
                simpan_data_persisten(st.session_state.lahan_tebu, st.session_state.lahan_non_tebu)
                st.success("Lahan dihapus.")
                st.rerun()


def render_jadwal_semua_tebu(items):
    if not items:
        return
    with st.expander("📅 Jadwal Agronomi Semua Blok Tebu (Bajak, Tanam, Pupuk, Gulma, Hama, Panen)", expanded=False):
        rows = []
        hari_ini = date.today()
        for x in items:
            jadwal = pastikan_jadwal_item(x)
            for j in jadwal:
                try:
                    tgl_j = date.fromisoformat(str(j.get("tanggal")))
                    selisih = (tgl_j - hari_ini).days
                except Exception:
                    selisih = 0
                if j.get("selesai"):
                    status_j = "✅ Selesai"
                elif selisih < 0:
                    status_j = f"⚠️ Terlewat ({abs(selisih)} hr)"
                elif selisih <= 7:
                    status_j = f"🔔 Segera (H-{selisih})"
                else:
                    status_j = f"⏳ Terjadwal (H-{selisih})"
                rows.append({
                    "Blok": x["nama_blok"],
                    "Kegiatan": j.get("kegiatan", "-"),
                    "Tanggal": j.get("tanggal", "-"),
                    "Status": status_j,
                    "Catatan": j.get("catatan") or "-",
                    "_sort": (1 if j.get("selesai") else 0, selisih),
                })
        rows.sort(key=lambda r: r["_sort"])
        df_j = pd.DataFrame([{k: v for k, v in r.items() if k != "_sort"} for r in rows])
        st.dataframe(df_j, use_container_width=True, hide_index=True)


def render_panel_drive_dan_reset(key_prefix: str):
    with st.expander("☁️ Backup / Sync Google Drive & ⚠️ Reset Data", expanded=False):
        payload_json = json.dumps(
            {
                "updated_at": datetime.now().isoformat(),
                "lahan_tebu": st.session_state.lahan_tebu,
                "lahan_non_tebu": st.session_state.lahan_non_tebu,
            },
            ensure_ascii=False,
            indent=2,
        )
        c_dl, c_sync, c_pull, c_rst = st.columns(4)
        c_dl.download_button(
            "⬇️ JSON",
            data=payload_json.encode("utf-8"),
            file_name="data_mitra_tebu.json",
            mime="application/json",
            use_container_width=True,
            key=f"dl_json_{key_prefix}",
        )
        if c_sync.button("☁️ Sync Drive", use_container_width=True, key=f"sync_drv_{key_prefix}"):
            ok, msg = sinkron_ke_drive(st.session_state.lahan_tebu, st.session_state.lahan_non_tebu)
            (st.success if ok else st.warning)(msg)
        if c_pull.button("📥 Tarik Drive", use_container_width=True, key=f"pull_drv_{key_prefix}"):
            res = muat_dari_drive()
            if res is None:
                st.warning("Gagal menarik data dari Google Drive (cek doGet di Apps Script).")
            else:
                tebu_d, non_d = res
                st.session_state.lahan_tebu = tebu_d
                st.session_state.lahan_non_tebu = non_d
                simpan_data_persisten(tebu_d, non_d)
                st.success("Data berhasil ditarik dari Google Drive.")
                st.rerun()
        if c_rst.button("🗑️ Kosongkan", type="secondary", use_container_width=True, key=f"rst_all_{key_prefix}"):
            st.session_state.lahan_tebu = []
            st.session_state.lahan_non_tebu = []
            simpan_data_persisten([], [])
            st.rerun()

        up_file = st.file_uploader("Upload Backup JSON untuk Restore", type=["json"], key=f"up_json_{key_prefix}")
        if up_file is not None:
            try:
                raw = json.loads(up_file.getvalue().decode("utf-8"))
                tebu_baru = list(raw.get("lahan_tebu", []))
                non_baru = list(raw.get("lahan_non_tebu", []))
                for x in tebu_baru:
                    pastikan_jadwal_item(x)
                st.session_state.lahan_tebu = tebu_baru
                st.session_state.lahan_non_tebu = non_baru
                simpan_data_persisten(tebu_baru, non_baru)
                st.success("Backup JSON berhasil di-restore.")
                st.rerun()
            except Exception as exc:
                st.error(f"File JSON tidak valid: {exc}")


# ================= INISIALISASI STATE =================
if "riwayat" not in st.session_state:
    st.session_state.riwayat = []
if "tampil_semua_pos" not in st.session_state:
    st.session_state.tampil_semua_pos = True
if "halaman_aktif" not in st.session_state:
    st.session_state.halaman_aktif = "beranda"
if "sub_kalkulator" not in st.session_state:
    st.session_state.sub_kalkulator = "input"
if "lahan_tebu" not in st.session_state or "lahan_non_tebu" not in st.session_state:
    loaded_tebu, loaded_non_tebu = muat_data_awal()
    st.session_state.lahan_tebu = loaded_tebu
    st.session_state.lahan_non_tebu = loaded_non_tebu

# ================= CSS =================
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
            padding-top: 1.0rem !important;
            padding-bottom: 2.2rem !important;
            max-width: 1320px !important;
        }}
        header[data-testid="stHeader"] {{ background: transparent !important; }}

        .tebu-hero {{
            position: relative;
            background:
                linear-gradient(95deg, rgba(13, 74, 38, 0.95) 0%, rgba(22, 102, 49, 0.86) 55%, rgba(34, 115, 52, 0.58) 100%),
                url("{URL_GAMBAR_TEBU}");
            background-size: cover;
            background-position: right center;
            border-radius: 20px;
            padding: 24px 30px;
            color: #FFFFFF;
            box-shadow: 0 12px 26px rgba(19, 78, 41, 0.24);
            margin-bottom: 12px;
            border: 1px solid rgba(255, 255, 255, 0.28);
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
        }}
        .tebu-hero-left {{ display: flex; align-items: center; gap: 16px; }}
        .tebu-hero-icon {{
            width: 56px; height: 56px; border-radius: 16px;
            background: rgba(255, 255, 255, 0.18);
            border: 1px solid rgba(255, 255, 255, 0.34);
            display: flex; align-items: center; justify-content: center; font-size: 28px;
        }}
        .tebu-hero-title {{ font-size: 1.65rem; font-weight: 800; margin: 0; color: #FFFFFF; }}
        .tebu-hero-sub {{ margin: 4px 0 0 0; font-size: 0.94rem; color: #E8F8EC; }}
        .tebu-slogan {{
            background: rgba(12, 48, 25, 0.82);
            border: 1px solid rgba(255, 255, 255, 0.30);
            border-radius: 14px; padding: 11px 20px;
            font-size: 0.92rem; font-weight: 800; color: #F7CE46;
        }}

        .welcome-banner {{
            background:
                radial-gradient(circle at 90% 15%, rgba(247, 206, 70, 0.26), transparent 42%),
                linear-gradient(135deg, #124829 0%, #1E6B3A 58%, #2E8B4B 100%);
            border-radius: 22px;
            padding: 32px 34px;
            color: #FFFFFF;
            margin-bottom: 14px;
            box-shadow: 0 14px 30px rgba(18, 72, 41, 0.22);
            border: 1px solid rgba(255, 255, 255, 0.22);
        }}
        .welcome-chip {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: rgba(255, 255, 255, 0.16);
            border: 1px solid rgba(255, 255, 255, 0.28);
            color: #FDE68A;
            padding: 5px 13px;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 700;
            margin-bottom: 12px;
        }}
        .welcome-title {{
            font-size: clamp(1.5rem, 2.5vw, 2.15rem);
            font-weight: 800;
            margin: 0 0 8px 0;
            line-height: 1.2;
        }}
        .welcome-desc {{
            margin: 0 0 18px 0;
            color: #E7F6EB;
            font-size: 0.98rem;
            max-width: 760px;
        }}
        .welcome-stats {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 12px;
        }}
        @media (max-width: 820px) {{ .welcome-stats {{ grid-template-columns: 1fr; }} }}
        .w-stat {{
            background: rgba(10, 38, 22, 0.45);
            border: 1px solid rgba(255, 255, 255, 0.18);
            border-radius: 14px;
            padding: 12px 16px;
        }}
        .w-stat-lbl {{ font-size: 0.78rem; color: #CBEAD3; font-weight: 600; }}
        .w-stat-val {{ font-size: 1.28rem; font-weight: 800; color: #FDE047; margin-top: 2px; }}

        .marquee-wrap {{
            overflow: hidden;
            white-space: nowrap;
            background: linear-gradient(90deg, #134A26 0%, #1F6E3C 50%, #134A26 100%);
            border: 1px solid rgba(255, 255, 255, 0.25);
            border-radius: 999px;
            padding: 9px 0;
            margin-bottom: 16px;
            box-shadow: 0 6px 16px rgba(19, 78, 41, 0.16);
        }}
        .marquee-track {{
            display: inline-block;
            padding-left: 100%;
            animation: marquee-scroll 18s linear infinite;
            color: #FDE047;
            font-weight: 800;
            font-size: 0.9rem;
            letter-spacing: 0.3px;
        }}
        .marquee-wrap:hover .marquee-track {{ animation-play-state: paused; }}
        @keyframes marquee-scroll {{
            0%   {{ transform: translateX(0%); }}
            100% {{ transform: translateX(-100%); }}
        }}

        .highlight-grid {{
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 12px;
            margin-top: 6px;
        }}
        @media (max-width: 960px) {{ .highlight-grid {{ grid-template-columns: repeat(2, 1fr); }} }}
        @media (max-width: 560px) {{ .highlight-grid {{ grid-template-columns: 1fr; }} }}
        .hl-card {{
            background: #F6FBF4;
            border: 1px solid #D7E7D4;
            border-radius: 16px;
            padding: 15px 16px;
            transition: transform 0.18s ease, box-shadow 0.18s ease;
        }}
        .hl-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 8px 18px rgba(22, 66, 36, 0.08);
        }}
        .hl-icon {{ font-size: 1.35rem; margin-bottom: 6px; }}
        .hl-title {{ font-size: 0.95rem; font-weight: 800; color: #163321; margin-bottom: 4px; }}
        .hl-desc {{ font-size: 0.82rem; color: #4A5F52; line-height: 1.4; margin: 0; }}

        .menu-card {{
            border-radius: 18px;
            padding: 20px 22px;
            border: 1px solid #DCE7DA;
            background: linear-gradient(180deg, #FFFFFF 0%, #F7FBF6 100%);
            margin-bottom: 10px;
            min-height: 148px;
        }}
        .menu-card-badge {{
            display: inline-block;
            font-size: 0.75rem;
            font-weight: 800;
            padding: 4px 10px;
            border-radius: 999px;
            margin-bottom: 10px;
            background: #E8F4E6;
            color: #1B5E20;
        }}
        .menu-card-title {{ font-size: 1.15rem; font-weight: 800; color: #163321; margin: 0 0 6px 0; }}
        .menu-card-text {{ font-size: 0.88rem; color: #4A5F52; margin: 0; line-height: 1.45; }}

        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background: #FFFFFF !important;
            border-radius: 18px !important;
            border: 1px solid #DCE7DA !important;
            box-shadow: 0 8px 22px rgba(21, 56, 34, 0.06) !important;
        }}
        .card-title-bar {{
            font-size: 1.08rem; font-weight: 800; color: #163321;
            padding-bottom: 10px; margin-bottom: 12px; border-bottom: 1.5px solid #ECF3EA;
        }}
        .kpi-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 14px; }}
        @media (max-width: 900px) {{ .kpi-row {{ grid-template-columns: 1fr; }} }}
        .kpi-box {{ border-radius: 16px; padding: 15px 12px; text-align: center; }}
        .kpi-box-mitra {{ background: linear-gradient(145deg, #2A7933 0%, #3E9A44 100%); color: #FFFFFF; }}
        .kpi-box-petani {{ background: linear-gradient(145deg, #F6C328 0%, #F9D74B 100%); color: #1B2D18; }}
        .kpi-box-do {{ background: linear-gradient(145deg, #1D5C2C 0%, #2C7A3B 100%); color: #FFFFFF; }}
        .kpi-title {{ font-size: 0.79rem; font-weight: 700; margin-bottom: 5px; }}
        .kpi-num {{ font-size: clamp(1.02rem, 1.4vw, 1.32rem); font-weight: 800; }}
        .tebu-table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; border: 1px solid #E2ECE0; }}
        .tebu-table thead th {{ background: #EBF4E9; color: #1A422A; font-weight: 700; padding: 8px 12px; text-align: left; }}
        .tebu-table thead th:last-child {{ text-align: right; }}
        .tebu-table tbody td {{ padding: 7px 12px; border-bottom: 1px solid #EFF5EE; }}
        .tebu-table tbody td:last-child {{ text-align: right; font-family: 'JetBrains Mono', monospace; font-weight: 600; }}
        .slip-pre {{
            background: #1B2820; color: #E5F3E8; font-family: 'JetBrains Mono', monospace;
            font-size: 0.72rem; line-height: 1.45; padding: 12px; border-radius: 12px;
            white-space: pre-wrap; margin-bottom: 8px;
        }}
        .stButton > button[kind="primary"],
        div[data-testid="stFormSubmitButton"] > button[kind="primary"] {{
            background: linear-gradient(135deg, #2A7933 0%, #3E9A44 100%) !important;
            color: #FFFFFF !important;
            border: none !important;
            border-radius: 12px !important;
            font-weight: 700 !important;
        }}

        /* CSS Tabel Lahan Cantik */
        .lahan-table-wrap {{
            width: 100%;
            overflow-x: auto;
            border: 1px solid #DCE7DA;
            border-radius: 16px;
            background: #FFFFFF;
            margin-top: 10px;
            margin-bottom: 12px;
            box-shadow: 0 6px 18px rgba(21, 56, 34, 0.05);
        }}
        .lahan-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.87rem;
            min-width: 780px;
        }}
        .lahan-table thead th {{
            background: linear-gradient(180deg, #E8F3E6 0%, #DCEBD9 100%);
            color: #163A24;
            font-weight: 800;
            padding: 11px 14px;
            text-align: left;
            border-bottom: 1.5px solid #C9DEC5;
            white-space: nowrap;
        }}
        .lahan-table tbody tr {{ transition: background 0.15s ease; }}
        .lahan-table tbody tr:nth-child(even) {{ background: #F9FCF8; }}
        .lahan-table tbody tr:hover {{ background: #EDF6EA; }}
        .lahan-table tbody td {{
            padding: 10px 14px;
            border-bottom: 1px solid #ECF3EA;
            color: #1E3225;
            vertical-align: middle;
        }}
        .lahan-table tbody tr:last-child td {{ border-bottom: none; }}
        .badge-kat {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 4px 10px;
            border-radius: 999px;
            font-size: 0.77rem;
            font-weight: 700;
            white-space: nowrap;
        }}
        .badge-pohon {{ background: #FFF3E0; color: #C65102; border: 1px solid #FFD699; }}
        .badge-dekat-panen {{ background: #FEF3C7; color: #B45309; border: 1px solid #F59E0B; }}
        .badge-sayur {{ background: #E8F5E9; color: #1E6B34; border: 1px solid #B7E1C1; }}
        .badge-pangan {{ background: #F1F8E9; color: #4B6E1D; border: 1px solid #D1E7B5; }}
        .badge-rc {{ background: #E3F2FD; color: #1565C0; border: 1px solid #BBDEFB; }}
        .badge-rawat {{ background: #FDECEA; color: #B71C1C; border: 1px solid #F5C2C0; }}
        .pill-luas {{
            display: inline-block;
            font-family: 'JetBrains Mono', monospace;
            font-weight: 700;
            font-size: 0.82rem;
            background: #EAF4E8;
            color: #1B5E20;
            padding: 3px 9px;
            border-radius: 8px;
            white-space: nowrap;
        }}
        .pill-rank {{
            display: inline-block;
            font-family: 'JetBrains Mono', monospace;
            font-weight: 800;
            font-size: 0.78rem;
            background: #FEF3C7;
            color: #92400E;
            border: 1px solid #F59E0B;
            padding: 2px 8px;
            border-radius: 8px;
            white-space: nowrap;
        }}
        .pill-umur {{
            display: inline-block;
            font-family: 'JetBrains Mono', monospace;
            font-weight: 600;
            font-size: 0.79rem;
            background: #F1F5F9;
            color: #334155;
            padding: 3px 8px;
            border-radius: 8px;
            white-space: nowrap;
        }}
        .btn-maps-pill {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
            padding: 5px 11px;
            border-radius: 999px;
            background: #1B6B3A;
            color: #FFFFFF !important;
            text-decoration: none !important;
            font-size: 0.78rem;
            font-weight: 700;
            white-space: nowrap;
        }}
        .btn-maps-pill:hover {{ background: #124C28; }}
    </style>
    """,
    unsafe_allow_html=True,
)

# ================= HEADER & BAR NAVIGASI =================
st.markdown(
    f"""
    <div class="tebu-hero">
        <div class="tebu-hero-left">
            <div class="tebu-hero-icon">🌾</div>
            <div>
                <h1 class="tebu-hero-title">Mitra Tebu Rusman</h1>
                <p class="tebu-hero-sub">Sistem pemetaan lahan, jadwal agronomi tebu, &amp; kalkulator kemitraan</p>
            </div>
        </div>
        <div class="tebu-slogan">🌿 Mitra Mandiri Rusman</div>
    </div>
    """,
    unsafe_allow_html=True,
)

nav0, nav1, nav2, nav3 = st.columns(4)
with nav0:
    if st.button("🏠 Beranda", use_container_width=True, type="primary" if st.session_state.halaman_aktif == "beranda" else "secondary"):
        st.session_state.halaman_aktif = "beranda"
        st.rerun()
with nav1:
    if st.button("🌱 Lahan Pribadi Non Tebu", use_container_width=True, type="primary" if st.session_state.halaman_aktif == "non_tebu" else "secondary"):
        st.session_state.halaman_aktif = "non_tebu"
        st.rerun()
with nav2:
    if st.button("🗺️ Lahan Tebu", use_container_width=True, type="primary" if st.session_state.halaman_aktif == "tebu" else "secondary"):
        st.session_state.halaman_aktif = "tebu"
        st.rerun()
with nav3:
    if st.button("🧮 Kalkulator Tebu", use_container_width=True, type="primary" if st.session_state.halaman_aktif == "kalkulator" else "secondary"):
        st.session_state.halaman_aktif = "kalkulator"
        st.rerun()


# ==============================================================================
# 0. TAB PENYAMBUTAN / BERANDA KREATIF
# ==============================================================================
if st.session_state.halaman_aktif == "beranda":
    total_non_ha = sum(float(x.get("luas_ha", 0)) for x in st.session_state.lahan_non_tebu)
    total_tebu_ha = sum(float(x.get("luas_ha", 0)) for x in st.session_state.lahan_tebu)
    drive_aktif = bool(ambil_drive_sync_url())

    st.markdown(
        f"""
        <div class="welcome-banner">
            <div class="welcome-chip">✨ {"Google Drive Sync Aktif" if drive_aktif else "Mode Lokal / Siap Sync Drive"} · {date.today().strftime("%d %B %Y")}</div>
            <h2 class="welcome-title">Selamat Datang di Ruang Kerja Mitra Tebu Rusman</h2>
            <p class="welcome-desc">
                Pantau batas petak satelit, urutan panen otomatis, jadwal agronomi blok tebu,
                hingga slip bagi hasil kemitraan dalam satu tempat. Pilih salah satu menu utama di bawah untuk mulai.
            </p>
            <div class="welcome-stats">
                <div class="w-stat">
                    <div class="w-stat-lbl">Lahan Pribadi Non Tebu</div>
                    <div class="w-stat-val">{len(st.session_state.lahan_non_tebu)} Petak · {total_non_ha:.2f} Ha</div>
                </div>
                <div class="w-stat">
                    <div class="w-stat-lbl">Blok Kemitraan Tebu</div>
                    <div class="w-stat-val">{len(st.session_state.lahan_tebu)} Blok · {total_tebu_ha:.2f} Ha</div>
                </div>
                <div class="w-stat">
                    <div class="w-stat-lbl">Riwayat Slip Sesi Ini</div>
                    <div class="w-stat-val">{len(st.session_state.riwayat)} Perhitungan</div>
                </div>
            </div>
        </div>
        <div class="marquee-wrap" title="Arahkan kursor untuk menjeda">
            <div class="marquee-track">
                🌾 Aplikasi dibuat oleh : Khoyrril Annam Rusmana &nbsp;&nbsp;•&nbsp;&nbsp; Mitra Mandiri Rusman &nbsp;&nbsp;•&nbsp;&nbsp; Aplikasi dibuat oleh : Khoyrril Annam Rusmana
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3 = st.columns(3, gap="medium")
    with k1:
        st.markdown(
            """
            <div class="menu-card">
                <div class="menu-card-badge">MENU 01 · PETAK PRIBADI</div>
                <h3 class="menu-card-title">🌱 Lahan Pribadi Non Tebu</h3>
                <p class="menu-card-text">Kelola kebun kelapa, hortikultura, dan tanaman pangan dengan peta satelit, badge kategori, dan tautan Google Maps.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Masuk ke Lahan Non Tebu →", type="primary", use_container_width=True, key="go_non_tebu"):
            st.session_state.halaman_aktif = "non_tebu"
            st.rerun()

    with k2:
        st.markdown(
            """
            <div class="menu-card">
                <div class="menu-card-badge">MENU 02 · PRIORITAS PANEN</div>
                <h3 class="menu-card-title">🗺️ Lahan Tebu</h3>
                <p class="menu-card-text">Cek urutan blok paling cepat panen, perubahan warna otomatis H-30, tautan Google Maps, dan jadwal agronomi.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Masuk ke Lahan Tebu →", type="primary", use_container_width=True, key="go_tebu"):
            st.session_state.halaman_aktif = "tebu"
            st.rerun()

    with k3:
        st.markdown(
            """
            <div class="menu-card">
                <div class="menu-card-badge">MENU 03 · KEMITRAAN</div>
                <h3 class="menu-card-title">🧮 Kalkulator Tebu</h3>
                <p class="menu-card-text">Hitung bagi hasil PC/RC, fee lahan, jatah DO, pengembalian modal, lalu cetak slip PDF siap bagikan.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Masuk ke Kalkulator Tebu →", type="primary", use_container_width=True, key="go_kalkulator"):
            st.session_state.halaman_aktif = "kalkulator"
            st.rerun()

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<div class="card-title-bar">✨ Yang Bikin Aplikasi Ini Menarik</div>', unsafe_allow_html=True)
        st.markdown(
            """
            <div class="highlight-grid">
                <div class="hl-card">
                    <div class="hl-icon">🛰️</div>
                    <div class="hl-title">Poligon Satelit &amp; Auto-Fit</div>
                    <div class="hl-desc">Batas blok tampil otomatis di peta satelit Esri, bisa klik titik keliling, dan langsung buka Google Maps.</div>
                </div>
                <div class="hl-card">
                    <div class="hl-icon">🚦</div>
                    <div class="hl-title">Radar Panen H-30</div>
                    <div class="hl-desc">Blok tebu otomatis diurutkan dari yang tercepat panen dan berubah warna saat mendekati masa tebang.</div>
                </div>
                <div class="hl-card">
                    <div class="hl-icon">📋</div>
                    <div class="hl-title">Checklist Agronomi Tebu</div>
                    <div class="hl-desc">Pantau bajak, tanam/kepras, gulma, pupuk, hama, sampai evaluasi panen per blok tebu.</div>
                </div>
                <div class="hl-card">
                    <div class="hl-icon">🧾</div>
                    <div class="hl-title">Slip Bagi Hasil &amp; Sync Drive</div>
                    <div class="hl-desc">Tarik data blok langsung ke kalkulator, salin slip cepat, ekspor PDF, dan backup ke Google Drive.</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if st.session_state.lahan_tebu:
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown('<div class="card-title-bar">⏱️ Sorotan Cepat: Blok Tebu Terdekat Panen</div>', unsafe_allow_html=True)
            top_tebu = sorted(st.session_state.lahan_tebu, key=lambda x: status_efektif_tebu(x)["prioritas_panen"])[:3]
            cols_s = st.columns(len(top_tebu))
            for idx_s, blk in enumerate(top_tebu):
                info_s = status_efektif_tebu(blk)
                sisa_s = info_s["sisa_hari"]
                label_s = "Siap Panen" if sisa_s <= 0 else f"H-{sisa_s} hari"
                cols_s[idx_s].metric(blk["nama_blok"], label_s, delta=f"Est. {info_s['est_panen']}")


# ==============================================================================
# 1. LAHAN PRIBADI NON TEBU (TANPA JADWAL AGRONOMI)
# ==============================================================================
elif st.session_state.halaman_aktif == "non_tebu":
    with st.container(border=True):
        st.markdown('<div class="card-title-bar">🌱 Lahan Pribadi Non Tebu</div>', unsafe_allow_html=True)
        items = st.session_state.lahan_non_tebu
        total_luas = sum(x["luas_ha"] for x in items)
        jenis_unik = sorted({x["jenis_tanaman"] for x in items if x.get("jenis_tanaman")})

        m1, m2, m3 = st.columns(3)
        m1.metric("Jumlah Petak", f"{len(items)} Petak")
        m2.metric("Total Luasan", f"{total_luas:.2f} Ha")
        m3.metric("Jenis Tanaman", ", ".join(jenis_unik[:2]) if jenis_unik else "-")

        if items:
            def popup_non_tebu(x):
                gmaps = url_google_maps(x["lat"], x["lon"])
                return (
                    f"<div style='font-family:sans-serif;font-size:12px;'>"
                    f"<b>{x['nama_blok']}</b><br>Tanaman: {x['jenis_tanaman']}<br>"
                    f"Kategori: {x['kategori']}<br>Lokasi: {x['lokasi']}<br>"
                    f"Luas: {x['luas_ha']} Ha | Air: {x['sistem_air']}<br>"
                    f"<a href='{gmaps}' target='_blank'>Buka di Google Maps</a><br>"
                    f"<i>{x['catatan']}</i></div>"
                )

            render_peta_keliling(items, HEX_STATUS_NON_TEBU, WARNA_STATUS_NON_TEBU, "non_tebu_main", height=430, popup_builder=popup_non_tebu, is_tebu=False)
            render_tabel_non_tebu_cantik(items)
            render_kelola_lahan(items, "lahan_non_tebu", "non_tebu")
        else:
            st.info("Belum ada data lahan pribadi non tebu. Klik '➕ Tambah Lahan Pribadi Non Tebu' di bawah untuk menambahkan.")

        render_panel_drive_dan_reset("non_tebu")

        with st.expander("➕ Tambah Lahan Pribadi Non Tebu", expanded=False):
            with st.expander("🖱️ Opsional: Preview / Ambil Titik di Peta", expanded=False):
                render_picker_poligon("nt", (-5.4500, 105.2700), items)

            with st.form("form_non_tebu", clear_on_submit=True):
                c1, c2 = st.columns(2)
                f_blok = c1.text_input("Nama Petak / Lahan", placeholder="Contoh: Kebun Samping Rumah")
                f_tanaman = c2.text_input("Jenis Tanaman", placeholder="Contoh: Pakcoy, Tomat, Kelapa")
                f_kategori = c1.selectbox("Kategori", list(WARNA_STATUS_NON_TEBU.keys()))
                f_lokasi = c2.text_input("Lokasi / Desa", value="Lampung")
                f_luas = c1.number_input("Luas (Ha)", min_value=0.01, value=float(st.session_state.get("luas_draft_nt", 0.5)), step=0.05)
                f_air = c2.selectbox("Sistem Air", ["Tadah Hujan", "Mulsa & Drip", "Sumur Bor", "Penyiraman Manual"])
                f_coord = c1.text_input("Koordinat Google Maps (lat, lon)", value=st.session_state.get("coord_txt_nt", "-5.450000, 105.270000"))
                f_poly_txt = st.text_area("Titik Keliling Opsional (1 baris = lat, lon)", value=st.session_state.get("poly_txt_nt", ""), height=80)
                f_catatan = st.text_area("Catatan Kondisi Lahan")

                if st.form_submit_button("Simpan Lahan Non Tebu", type="primary", use_container_width=True):
                    parsed_c = parse_koordinat_petak(f_coord)
                    parsed_p = parse_poligon_keliling(f_poly_txt)
                    if not f_blok.strip() or not f_tanaman.strip():
                        st.warning("Nama Petak dan Jenis Tanaman wajib diisi.")
                    elif parsed_p is None:
                        st.error("Format titik keliling tidak valid.")
                    elif parsed_c is None and len(parsed_p) < 3:
                        st.error("Isi Koordinat Google Maps yang valid (lat, lon).")
                    else:
                        lat, lon = centroid_poligon(parsed_p) if (parsed_p and parsed_c is None) else parsed_c
                        items.append({
                            "nama_blok": f_blok.strip(),
                            "jenis_tanaman": f_tanaman.strip(),
                            "kategori": f_kategori,
                            "lokasi": f_lokasi.strip() or "-",
                            "luas_ha": f_luas,
                            "sistem_air": f_air,
                            "lat": lat,
                            "lon": lon,
                            "poligon": parsed_p,
                            "catatan": f_catatan.strip() or "-",
                        })
                        for k in ("coord_txt_nt", "poly_txt_nt", "luas_draft_nt", "draft_poly_nt"):
                            st.session_state.pop(k, None)
                        ok = simpan_data_persisten(st.session_state.lahan_tebu, items)
                        st.success(f"Tersimpan{'' if ok else ' (memori sesi)'}: {f_blok}")
                        st.rerun()


# ==============================================================================
# 2. LAHAN TEBU (PETAKAN SATELIT + GOOGLE MAPS + UMUR TANAM + JADWAL AGRONOMI)
# ==============================================================================
elif st.session_state.halaman_aktif == "tebu":
    with st.container(border=True):
        st.markdown('<div class="card-title-bar">🗺️ Lahan Tebu — Umur Tanam, Prioritas Panen &amp; Jadwal</div>', unsafe_allow_html=True)
        items = st.session_state.lahan_tebu
        total_luas = sum(x["luas_ha"] for x in items)

        siap_panen = 0
        for x in items:
            info_x = status_efektif_tebu(x)
            if info_x["status"] in ("Siap Panen", "Mendekati Panen"):
                siap_panen += 1

        m1, m2, m3 = st.columns(3)
        m1.metric("Total Blok Tebu", f"{len(items)} Blok")
        m2.metric("Total Luas Tebu", f"{total_luas:.2f} Ha")
        m3.metric("Mendekati / Siap Panen", f"{siap_panen} Blok")

        if items:
            urutan_panen = sorted(items, key=lambda x: status_efektif_tebu(x)["prioritas_panen"])
            with st.expander("🏆 Urutan Blok Tebu Paling Cepat Panen (Berdasarkan Tanggal Tanam)", expanded=True):
                cols_p = st.columns(min(3, len(urutan_panen)))
                for idx_p, blk in enumerate(urutan_panen[:3], start=1):
                    info_p = status_efektif_tebu(blk)
                    sisa = info_p["sisa_hari"]
                    ket_sisa = "Sudah masuk masa panen" if sisa <= 0 else f"H-{sisa} hari lagi"
                    cols_p[idx_p - 1].info(
                        f"**#{idx_p} · {blk['nama_blok']}**\n"
                        f"Tgl Tanam: `{blk.get('tanggal_tanam', '-')}`\n"
                        f"Est. Panen: `{info_p['est_panen']}` ({ket_sisa})"
                    )

            def popup_tebu(x):
                info_t = status_efektif_tebu(x)
                hari, bln, est_panen = info_umur_tanam(x.get("tanggal_tanam", ""), int(x.get("target_panen_bulan", 11)))
                gmaps = url_google_maps(x["lat"], x["lon"])
                jadwal_lbl, _ = ringkasan_jadwal_berikutnya(x)
                return (
                    f"<div style='font-family:sans-serif;font-size:12px;'>"
                    f"<b>{x['nama_blok']}</b><br>Petani: {x['petani']}<br>"
                    f"Varietas: {x['varietas']} ({x['tipe']})<br>"
                    f"Status Efektif: <b>{info_t['status']}</b><br>"
                    f"Umur Tanam: {bln:.1f} bln ({hari} hr) | Est. Panen: {est_panen}<br>"
                    f"Jadwal: {jadwal_lbl}<br>"
                    f"Luas: {x['luas_ha']} Ha | pH: {x['ph_tanah']}<br>"
                    f"<a href='{gmaps}' target='_blank'>Buka di Google Maps</a><br>"
                    f"<i>{x['catatan']}</i></div>"
                )

            render_peta_keliling(items, HEX_STATUS_TEBU, WARNA_STATUS_TEBU, "tebu_main", height=450, popup_builder=popup_tebu, is_tebu=True)
            st.caption("Warna otomatis: 🟢 PC | 🔵 RC | 🟨 Mendekati Panen (≤ 30 hr) | 🟠 Siap Panen | 🔴 Perlu Perawatan / Hama")
            render_tabel_tebu_cantik(items)
            render_jadwal_semua_tebu(items)

            pilih_map = st.selectbox("Buka Cepat Lokasi Blok di Google Maps", [x["nama_blok"] for x in items], key="gmaps_quick_tebu")
            target_m = next((x for x in items if x["nama_blok"] == pilih_map), None)
            if target_m:
                st.link_button("📍 Buka di Google Maps", url_google_maps(target_m["lat"], target_m["lon"]))

            render_kelola_lahan(items, "lahan_tebu", "tebu")
        else:
            st.info("Belum ada data blok tebu. Klik '➕ Tambah Blok Tebu Baru' di bawah untuk menambahkan.")

        render_panel_drive_dan_reset("tebu")

        with st.expander("➕ Tambah Blok Tebu Baru", expanded=False):
            with st.expander("🖱️ Opsional: Preview / Ambil Titik di Peta", expanded=False):
                render_picker_poligon("tebu", (-4.8765, 105.2345), items)

            with st.form("form_tebu", clear_on_submit=True):
                c1, c2 = st.columns(2)
                f_blok = c1.text_input("Nama Blok / Lokasi", placeholder="Contoh: Blok C1 - Terbanggi")
                f_petani = c2.text_input("Nama Petani", placeholder="Contoh: Bapak Budi")
                f_var = c1.text_input("Varietas", value="RGM 1010")
                f_tipe = c2.selectbox("Tipe Tanam (Kalkulator)", ["PC (Plant Cane)", "RC (Ratoon Cane)"])
                f_tgl = c1.date_input("Tanggal Tanam / Kepras", value=date.today())
                f_target_bln = c2.number_input("Target Umur Panen (Bulan)", min_value=6, max_value=18, value=11, step=1)
                f_status = c1.selectbox("Status Peta", list(WARNA_STATUS_TEBU.keys()))
                f_luas = c2.number_input("Luas (Ha)", min_value=0.01, value=float(st.session_state.get("luas_draft_tebu", 1.0)), step=0.05)
                f_ph = c1.number_input("pH Tanah", min_value=3.0, max_value=9.0, value=6.0, step=0.1)
                f_drain = c2.selectbox("Drainase", ["Baik", "Sedang", "Tergenang / Buruk"])
                f_irig = c1.selectbox("Irigasi", ["Tadah Hujan", "Sumur Bor", "Irigasi Teknis"])
                f_coord = c2.text_input("Koordinat Google Maps (lat, lon)", value=st.session_state.get("coord_txt_tebu", "-4.876500, 105.234500"))
                f_poly_txt = st.text_area("Titik Keliling Opsional (1 baris = lat, lon)", value=st.session_state.get("poly_txt_tebu", ""), height=80)
                f_catatan = st.text_area("Catatan Lapangan")

                if st.form_submit_button("Simpan Blok Tebu", type="primary", use_container_width=True):
                    parsed_c = parse_koordinat_petak(f_coord)
                    parsed_p = parse_poligon_keliling(f_poly_txt)
                    if not f_blok.strip() or not f_petani.strip():
                        st.warning("Nama Blok dan Nama Petani wajib diisi.")
                    elif parsed_p is None:
                        st.error("Format titik keliling tidak valid.")
                    elif parsed_c is None and len(parsed_p) < 3:
                        st.error("Isi Koordinat Google Maps yang valid (lat, lon).")
                    else:
                        lat, lon = centroid_poligon(parsed_p) if (parsed_p and parsed_c is None) else parsed_c
                        tgl_iso = f_tgl.isoformat()
                        items.append({
                            "nama_blok": f_blok.strip(),
                            "petani": f_petani.strip(),
                            "varietas": f_var.strip() or "RGM 1010",
                            "tipe": f_tipe,
                            "status_lahan": f_status,
                            "tanggal_tanam": tgl_iso,
                            "target_panen_bulan": int(f_target_bln),
                            "luas_ha": f_luas,
                            "ph_tanah": f_ph,
                            "drainase": f_drain,
                            "irigasi": f_irig,
                            "lat": lat,
                            "lon": lon,
                            "poligon": parsed_p,
                            "catatan": f_catatan.strip() or "-",
                            "jadwal_kegiatan": buat_jadwal_default(tgl_iso, target_bulan=int(f_target_bln)),
                        })
                        for k in ("coord_txt_tebu", "poly_txt_tebu", "luas_draft_tebu", "draft_poly_tebu"):
                            st.session_state.pop(k, None)
                        ok = simpan_data_persisten(items, st.session_state.lahan_non_tebu)
                        st.success(f"Tersimpan{'' if ok else ' (memori sesi)'}: {f_blok}")
                        st.rerun()


# ==============================================================================
# 3. KALKULATOR TEBU (INPUT + RINGKASAN HASIL)
# ==============================================================================
else:
    sub1, sub2, _ = st.columns([1.4, 1.4, 3.2])
    with sub1:
        if st.button("🧮 Input Kemitraan", use_container_width=True, type="primary" if st.session_state.sub_kalkulator == "input" else "secondary"):
            st.session_state.sub_kalkulator = "input"
            st.rerun()
    with sub2:
        if st.button("📊 Ringkasan Hasil", use_container_width=True, type="primary" if st.session_state.sub_kalkulator == "ringkasan" else "secondary"):
            st.session_state.sub_kalkulator = "ringkasan"
            st.rerun()

    nama_mitra = st.session_state.get("inp_nama_mitra", "Mitra Utama")
    nama_petani = st.session_state.get("inp_nama_petani", "Petani")
    lokasi = st.session_state.get("inp_lokasi", "Blok 1")
    tipe_tanam = st.session_state.get("inp_tipe_tanam", "PC (Plant Cane)")
    luas_ha = st.session_state.get("inp_luas_ha", 1.0)
    mode_pendapatan = st.session_state.get("inp_mode_pendapatan", "Input langsung (Rp)")
    pendapatan_kotor = parse_nominal(st.session_state.get("rupiah_pendapatan_kotor", "50.000.000"), default=50_000_000.0)
    if mode_pendapatan != "Input langsung (Rp)":
        bobot_ton = st.session_state.get("inp_bobot_ton", 60.0)
        harga_per_ton = parse_nominal(st.session_state.get("rupiah_harga_per_ton", "850.000"), default=850_000.0)
        pendapatan_kotor = bobot_ton * harga_per_ton

    mode_modal = st.session_state.get("inp_mode_modal", "Rincian per pos (PC / RC)")
    rincian_modal = {}
    if mode_modal == "Rincian per pos (PC / RC)":
        daftar_pos = POS_PC if tipe_tanam.startswith("PC") else POS_RC
        prefix = "pc" if tipe_tanam.startswith("PC") else "rc"
        for pos in daftar_pos:
            slug = pos.lower().replace(" ", "_")
            rincian_modal[pos] = parse_nominal(st.session_state.get(f"rupiah_{prefix}_{slug}", "0"), default=0.0)
        modal = sum(rincian_modal.values())
    else:
        modal = parse_nominal(st.session_state.get("rupiah_modal_langsung", "15.000.000"), default=15_000_000.0)

    persen_per_ha = st.session_state.get("inp_persen_per_ha", 10.0)
    persen_do_per_ha = st.session_state.get("inp_persen_do_per_ha", 0.0)
    porsi_mitra_sisa = st.session_state.get("inp_porsi_mitra_sisa", 50.0)
    biaya_lain = parse_nominal(st.session_state.get("rupiah_biaya_lain", "0"), default=0.0)

    if st.session_state.sub_kalkulator == "input":
        col_in, col_out = st.columns([1.08, 1.22], gap="large")
        in_box = col_in.container(border=True)
        out_box = col_out.container(border=True)
    else:
        in_box = None
        out_box = st.container(border=True)

    hitung_klik = False
    simpan_klik = False

    if in_box is not None:
        with in_box:
            st.markdown('<div class="card-title-bar">🌿 Data Kemitraan &amp; Input</div>', unsafe_allow_html=True)
            opsi_blok = ["-- Input Manual --"] + [x["nama_blok"] for x in st.session_state.lahan_tebu]
            pilih_blok = st.selectbox("Tarik dari Blok Tebu", opsi_blok, key="select_blok_tebu")
            if pilih_blok != "-- Input Manual --":
                data_t = next((x for x in st.session_state.lahan_tebu if x["nama_blok"] == pilih_blok), None)
                if data_t and st.session_state.get("last_blok_tebu") != pilih_blok:
                    st.session_state["inp_nama_petani"] = data_t["petani"]
                    st.session_state["inp_lokasi"] = data_t["nama_blok"]
                    st.session_state["inp_tipe_tanam"] = data_t["tipe"]
                    st.session_state["inp_luas_ha"] = float(data_t["luas_ha"])
                    st.session_state["last_blok_tebu"] = pilih_blok
                    st.rerun()
                if data_t:
                    hari, bln, est_p = info_umur_tanam(data_t.get("tanggal_tanam", ""), int(data_t.get("target_panen_bulan", 11)))
                    st.caption(f"Umur blok: **{bln:.1f} bln** ({hari} hr) · Est. panen: **{est_p}**")
            else:
                st.session_state["last_blok_tebu"] = "-- Input Manual --"

            c1, c2 = st.columns(2)
            nama_mitra = c1.text_input("Nama Mitra", value=nama_mitra, key="inp_nama_mitra")
            nama_petani = c2.text_input("Nama Petani", value=nama_petani, key="inp_nama_petani")
            lokasi = st.text_input("Lokasi / Blok", value=lokasi, key="inp_lokasi")

            t1, t2 = st.columns(2)
            tipe_tanam = t1.selectbox("Tipe Tanam", ["PC (Plant Cane)", "RC (Ratoon Cane)"], index=0 if tipe_tanam.startswith("PC") else 1, key="inp_tipe_tanam")
            luas_ha = t2.number_input("Luas (Ha)", min_value=0.01, value=float(luas_ha), step=0.25, key="inp_luas_ha")

            st.divider()
            mode_pendapatan = st.radio("Sumber Pendapatan Kotor", ["Input langsung (Rp)", "Hitung dari Bobot (ton) × Harga/ton (Rp)"], index=0 if mode_pendapatan == "Input langsung (Rp)" else 1, key="inp_mode_pendapatan")
            if mode_pendapatan == "Input langsung (Rp)":
                pendapatan_kotor = input_rupiah_bertitik("Total Pendapatan Kotor (Rp)", "pendapatan_kotor", 50_000_000.0)
            else:
                b1, b2 = st.columns(2)
                bobot_ton = b1.number_input("Bobot (ton)", min_value=0.0, value=60.0, step=1.0, key="inp_bobot_ton")
                harga_per_ton = input_rupiah_bertitik("Harga/ton (Rp)", "harga_per_ton", 850_000.0)
                pendapatan_kotor = bobot_ton * harga_per_ton

            st.divider()
            mode_modal = st.radio("Input Modal", ["Rincian per pos (PC / RC)", "Input langsung total modal (Rp)"], index=0 if mode_modal == "Rincian per pos (PC / RC)" else 1, horizontal=True, key="inp_mode_modal")
            rincian_modal = {}
            if mode_modal == "Rincian per pos (PC / RC)":
                daftar_pos = POS_PC if tipe_tanam.startswith("PC") else POS_RC
                prefix = "pc" if tipe_tanam.startswith("PC") else "rc"
                ditampilkan = daftar_pos if st.session_state.tampil_semua_pos else daftar_pos[:5]
                for pos in daftar_pos:
                    slug = pos.lower().replace(" ", "_")
                    if pos in ditampilkan:
                        rincian_modal[pos] = input_rupiah_bertitik(f"{daftar_pos.index(pos)+1}. {pos} (Rp)", f"{prefix}_{slug}", 0.0)
                    else:
                        rincian_modal[pos] = parse_nominal(st.session_state.get(f"rupiah_{prefix}_{slug}", "0"), default=0.0)
                modal = sum(rincian_modal.values())
                st.success(f"Total Modal: **{format_rp(modal)}**")
                if st.button("＋ Tampilkan Semua Pos" if not st.session_state.tampil_semua_pos else "Ringkas Pos", use_container_width=True):
                    st.session_state.tampil_semua_pos = not st.session_state.tampil_semua_pos
                    st.rerun()
            else:
                modal = input_rupiah_bertitik("Modal Disetor Mitra (Rp)", "modal_langsung", 15_000_000.0)

            p1, p2 = st.columns(2)
            persen_per_ha = p1.number_input("Fee/Ha (% dr Modal)", min_value=0.0, value=float(persen_per_ha), step=1.0, key="inp_persen_per_ha")
            persen_do_per_ha = p2.number_input("DO/Ha (% dr Kotor)", min_value=0.0, value=float(persen_do_per_ha), step=0.5, key="inp_persen_do_per_ha")
            porsi_mitra_sisa = st.number_input("Sisa Hasil Mitra (% dr Bersih)", min_value=0.0, max_value=100.0, value=float(porsi_mitra_sisa), step=5.0, key="inp_porsi_mitra_sisa")
            biaya_lain = input_rupiah_bertitik("Biaya Tambahan (Rp)", "biaya_lain", 0.0)

            hitung_klik = st.button("🧮 Hitung & Buka Ringkasan", type="primary", use_container_width=True)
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
        st.session_state.sub_kalkulator = "ringkasan"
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
            "Total Mitra": format_rp(hasil["total_diterima_mitra"]),
            "Total Petani": format_rp(hasil["total_diterima_petani"]),
            "Total DO": format_rp(hasil["total_diterima_do"]),
        })
        st.toast("Ditambahkan ke riwayat sesi.", icon="✅")

    with out_box:
        st.markdown('<div class="card-title-bar">📊 Ringkasan Hasil</div>', unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="kpi-row">
                <div class="kpi-box kpi-box-mitra"><div class="kpi-title">Total Diterima Mitra</div><div class="kpi-num">{format_rp(hasil["total_diterima_mitra"])}</div></div>
                <div class="kpi-box kpi-box-petani"><div class="kpi-title">Total Diterima Petani</div><div class="kpi-num">{format_rp(hasil["total_diterima_petani"])}</div></div>
                <div class="kpi-box kpi-box-do"><div class="kpi-title">Total Diterima DO</div><div class="kpi-num">{format_rp(hasil["total_diterima_do"])}</div></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        rows = [
            ("Pendapatan Kotor", format_rp(pendapatan_kotor)),
            ("Total Modal Produksi", format_rp(modal)),
            ("Fee Lahan", format_rp(hasil["fee_hektare"])),
            ("Jatah DO", format_rp(hasil["bagian_do"])),
            ("Biaya Tambahan", format_rp(biaya_lain)),
            ("Pengembalian Modal", format_rp(hasil["pengembalian_modal"])),
            ("Sisa Modal Belum Kembali", format_rp(hasil["sisa_modal_belum_kembali"])),
            ("Pendapatan Bersih", format_rp(hasil["laba_bersih"])),
            ("Bagian Sisa Mitra", format_rp(hasil["bagian_mitra_sisa"])),
            ("Bagian Sisa Petani", format_rp(hasil["bagian_petani_sisa"])),
        ]
        st.markdown(
            "<table class='tebu-table'><thead><tr><th>Komponen</th><th>Nilai</th></tr></thead><tbody>"
            + "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in rows)
            + "</tbody></table>",
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        st.markdown(f'<div class="slip-pre">{teks_slip}</div>', unsafe_allow_html=True)
        b_salin, b_unduh = st.columns(2)
        if b_salin.button("📋 Salin Slip", use_container_width=True):
            esc = teks_slip.replace("\\", "\\\\").replace("`", "\\`").replace("$", "\\$")
            components.html(f"<script>navigator.clipboard.writeText(`{esc}`);</script>", height=0)
            st.toast("Slip disalin!", icon="✅")
        b_unduh.download_button("⬇️ Unduh PDF", data=pdf_bytes, file_name="slip_bagi_hasil_tebu.pdf", mime="application/pdf", use_container_width=True)

    if st.session_state.riwayat:
        st.divider()
        df_r = pd.DataFrame(st.session_state.riwayat)
        st.dataframe(df_r, use_container_width=True)
        buf = io.StringIO()
        df_r.to_csv(buf, index=False)
        st.download_button("Unduh Riwayat (.csv)", data=buf.getvalue().encode("utf-8"), file_name="riwayat_tebu.csv", mime="text/csv")
