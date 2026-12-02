import hmac
import html
import re
import sqlite3
from datetime import datetime

import pandas as pd
import streamlit as st

# =========================================================
# PANTAUSEHAT — Pemantauan Pasien Diabetes & Hipertensi
# Peran: Pasien (update kondisi sendiri) & Tenaga Kesehatan (pantau jarak jauh)
# Penyimpanan: SQLite lokal (pantausehat.db) -- cukup untuk 1 instance deploy
# yang diakses bareng-bareng oleh pasien & nakes lewat link yang sama.
# =========================================================

st.set_page_config(page_title="PantauSehat", page_icon="💙", layout="wide", initial_sidebar_state="expanded")

DB_PATH = "pantausehat.db"

# Daftar rumah sakit -> kode akses tenaga kesehatan.
# Kode di bawah HANYA untuk demo. Saat deploy, ganti lewat .streamlit/secrets.toml:
#   [kode_rs]
#   "RS Contoh A" = "kode-rahasia-a"
KODE_DEMO = {"RS Contoh A": "demo-a", "RS Contoh B": "demo-b", "RS Contoh C": "demo-c"}
try:
    KODE_RS = dict(st.secrets["kode_rs"])
except (KeyError, FileNotFoundError):
    KODE_RS = KODE_DEMO

# -------------------- CSS --------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;700;800;900&display=swap');
:root{
  --blue:#2f6bff; --blue-dark:#1f4fd1; --teal:#0d9488; --teal-dark:#0a7568; --teal-bg:#e3f7f3;
  --navy:#0f2350; --muted:#6b7fa3; --line:#e7ecf7; --ok:#12a05c; --ok-bg:#eafaf1;
  --warn:#b45309; --warn-bg:#fff6e6; --bad:#e5484d; --bad-bg:#fdecec;
}
html, body, [class*="css"] { font-family: 'Nunito', sans-serif !important; color: var(--navy); }
.stApp { background: radial-gradient(1200px 500px at 90% -10%, #e9f3ff 0%, transparent 60%),
                     radial-gradient(900px 400px at -10% 10%, #e3f7f3 0%, transparent 55%), #f3f6fb; }
.block-container { padding-top: 1.2rem; padding-bottom: 2rem; }
section[data-testid="stSidebar"] { background: #ffffff; border-right: 1px solid var(--line); }
section[data-testid="stSidebar"] * { color: var(--navy) !important; }
section[data-testid="stSidebar"] button { background: #fff !important; border: 2px solid var(--blue) !important; }

.hero { position: relative; overflow: hidden; padding: 1.5rem 1.6rem; border-radius: 22px;
        background: linear-gradient(135deg,var(--teal-dark),var(--blue)); color: #fff; margin-bottom: 1.2rem; }
.hero .bub { position: absolute; border-radius: 50%; background: rgba(255,255,255,.14); }
.hero .b1 { width: 170px; height: 170px; top: -70px; right: -50px; }
.hero .b2 { width: 100px; height: 100px; bottom: -40px; right: 130px; background: rgba(255,255,255,.10); }
.hero-top { display: flex; align-items: center; gap: 12px; position: relative; z-index: 1; }
.hero-avatar { width: 46px; height: 46px; border-radius: 50%; background: rgba(255,255,255,.22);
               display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.hero h1 { margin: 0; font-size: 1.55rem; font-weight: 900; position: relative; z-index: 1; }
.hero p { margin: .3rem 0 0; opacity: .92; font-weight: 600; position: relative; z-index: 1; }
.hero .deco { position: absolute; right: 26px; top: 50%; transform: translateY(-50%); display: flex;
              gap: 12px; opacity: .45; z-index: 0; }

.card-head { display: flex; align-items: center; gap: 10px; margin-bottom: 2px; }
.icon-badge { width: 34px; height: 34px; border-radius: 11px; display: flex; align-items: center;
              justify-content: center; flex-shrink: 0; }
.ib-blue { background: #dbe7ff; color: var(--blue-dark); }
.ib-teal { background: var(--teal-bg); color: var(--teal-dark); }
.card-head h3 { margin: 0; font-size: 1.03rem; }
.hint { color: var(--muted); font-size: .84rem; margin: 6px 0 12px; }

.badge { display: inline-flex; align-items: center; gap: 4px; font-weight: 800; font-size: .74rem;
         padding: 3px 10px; border-radius: 999px; }
.b-ok { background: var(--ok-bg); color: var(--ok); }
.b-warn { background: var(--warn-bg); color: var(--warn); }
.b-bad { background: var(--bad-bg); color: var(--bad); }
.b-muted { background: #eef2fb; color: var(--muted); }
.chip { font-weight: 800; font-size: .76rem; padding: 4px 11px; border-radius: 999px; margin-right: 6px;
        display: inline-flex; align-items: center; gap: 4px; }
.chip-blue { background: #dbe7ff; color: var(--blue-dark); }
.chip-teal { background: var(--teal-bg); color: var(--teal-dark); }
.chip-pink { background: #ffe4ee; color: #c0266f; }

.prow { border: 2px solid var(--line); border-radius: 14px; padding: 11px 14px; margin-bottom: 8px;
        background: #fff; transition: box-shadow .15s; }
.prow.alert { border-left: 5px solid var(--bad); background: linear-gradient(90deg,#fff6f6,#fff); }
.prow-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.prow-name { font-weight: 900; }
.prow-meta { color: var(--muted); font-size: .78rem; margin-top: 3px; }

div[data-testid="stRadio"] label, div[data-testid="stRadio"] label p { color: var(--navy) !important; }
div[data-testid="stForm"] {
    background: #fff; border: 1px solid var(--line); border-radius: 18px;
    padding: 1.15rem 1.25rem 0.35rem; box-shadow: 0 10px 26px rgba(15,35,80,.07);
}
div[data-testid="stForm"] * { color: var(--navy) !important; }
div[data-testid="stForm"] input, div[data-testid="stForm"] textarea { background: #fff !important; }
div[data-testid="stForm"] button[kind="formSubmit"] { background: var(--teal-dark) !important; color: #fff !important; border: none !important; }
hr { border-color: var(--line) !important; }
</style>
""", unsafe_allow_html=True)

ICONS = {
    "heart": '<path d="M19 14c1.5-1.5 2.5-3 2.5-5A4.5 4.5 0 0 0 13 7l-1 1-1-1a4.5 4.5 0 0 0-8.5 2c0 2 1 3.5 2.5 5L12 21Z"/>',
    "droplet": '<path d="M12 2s6 7.5 6 12a6 6 0 0 1-12 0c0-4.5 6-12 6-12Z"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a8 8 0 0 1 16 0v1"/>',
    "stethoscope": '<path d="M4 4v6a5 5 0 0 0 10 0V4"/><path d="M19 10v2a7 7 0 0 1-14 0"/><circle cx="19" cy="7" r="2"/>',
    "cross": '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
    "pill": '<path d="M10.5 20.5 3.5 13.5a5 5 0 0 1 7-7l7 7a5 5 0 0 1-7 7Z"/><path d="M8.5 8.5l7 7"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "alert": '<path d="m10.3 3.9-7.9 13a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3l-7.9-13a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
}


def icon(name, size=18, color="currentColor", stroke=2):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" '
            f'style="display:inline-block;vertical-align:middle">{ICONS[name]}</svg>')


# -------------------- DB helpers --------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute("""CREATE TABLE IF NOT EXISTS patients (
        id TEXT PRIMARY KEY, nama TEXT, usia INTEGER, diagnosis TEXT,
        target_glukosa REAL, target_sistol REAL, target_diastol REAL, updated_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id TEXT, ts TEXT,
        glukosa REAL, sistol REAL, diastol REAL, berat REAL, catatan TEXT)""")
    # database lama belum punya kolom rumah sakit
    if "rs" not in [c["name"] for c in conn.execute("PRAGMA table_info(patients)")]:
        conn.execute("ALTER TABLE patients ADD COLUMN rs TEXT")
    conn.commit()
    conn.close()


def slugify(nama):
    s = re.sub(r"[^a-z0-9]+", "-", nama.strip().lower()).strip("-")
    return s or "pasien"


def upsert_patient(pid, nama, usia=None, diagnosis=None, target_glukosa=None, target_sistol=None, target_diastol=None, rs=None):
    conn = get_conn()
    now = datetime.now().isoformat(timespec="minutes")
    existing = conn.execute("SELECT id FROM patients WHERE id=?", (pid,)).fetchone()
    diag_str = ",".join(diagnosis or [])
    if existing:
        conn.execute(
            "UPDATE patients SET nama=?, usia=?, diagnosis=?, target_glukosa=?, target_sistol=?, target_diastol=?, updated_at=? WHERE id=?",
            (nama, usia, diag_str, target_glukosa, target_sistol, target_diastol, now, pid),
        )
    else:
        conn.execute(
            "INSERT INTO patients (id, nama, usia, diagnosis, target_glukosa, target_sistol, target_diastol, updated_at, rs) VALUES (?,?,?,?,?,?,?,?,?)",
            (pid, nama, usia, diag_str, target_glukosa, target_sistol, target_diastol, now, rs),
        )
    conn.commit()
    conn.close()


def add_entry(pid, glukosa, sistol, diastol, berat, catatan):
    conn = get_conn()
    now = datetime.now().isoformat(timespec="minutes")
    conn.execute(
        "INSERT INTO entries (patient_id, ts, glukosa, sistol, diastol, berat, catatan) VALUES (?,?,?,?,?,?,?)",
        (pid, now, glukosa, sistol, diastol, berat, catatan),
    )
    conn.execute("UPDATE patients SET updated_at=? WHERE id=?", (now, pid))
    conn.commit()
    conn.close()


def get_patient(pid):
    conn = get_conn()
    row = conn.execute("SELECT * FROM patients WHERE id=?", (pid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_entries(pid, limit=200):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM entries WHERE patient_id=? ORDER BY id DESC LIMIT ?", (pid, limit)
    ).fetchall()
    conn.close()
    return [dict(r) for r in reversed(rows)]  # ascending (lama -> baru)


def list_patients(rs):
    conn = get_conn()
    patients = conn.execute("SELECT * FROM patients WHERE rs=? ORDER BY updated_at DESC", (rs,)).fetchall()
    result = []
    for p in patients:
        last = conn.execute(
            "SELECT * FROM entries WHERE patient_id=? ORDER BY id DESC LIMIT 1", (p["id"],)
        ).fetchone()
        result.append({**dict(p), "last": dict(last) if last else None})
    conn.close()
    return result


init_db()

# -------------------- Status helpers --------------------
def status_glukosa(v):
    if v is None:
        return None
    if v < 70:
        return "Rendah", "b-bad"
    if v <= 130:
        return "Normal", "b-ok"
    if v <= 180:
        return "Tinggi", "b-warn"
    return "Tinggi berat", "b-bad"


def status_tensi(sis, dia):
    if sis is None or dia is None:
        return None
    if sis < 120 and dia < 80:
        return "Normal", "b-ok"
    if sis < 140 and dia < 90:
        return "Agak tinggi", "b-warn"
    return "Hipertensi", "b-bad"


def badge(pair):
    if not pair:
        return '<span class="badge b-muted">—</span>'
    label, cls = pair
    ic = "check" if cls == "b-ok" else "alert"
    return f'<span class="badge {cls}">{icon(ic, 11, "currentColor", 2.5)}{label}</span>'


def is_alert(p):
    last = p.get("last")
    if not last:
        return False
    sg = status_glukosa(last["glukosa"])
    st_ = status_tensi(last["sistol"], last["diastol"])
    return (sg and sg[1] == "b-bad") or (st_ and st_[1] == "b-bad")


def diag_label(diag_str):
    if not diag_str:
        return '<span class="chip b-muted">Belum diisi</span>'
    chips = []
    for d in diag_str.split(","):
        if d == "diabetes":
            chips.append(f'<span class="chip chip-blue">{icon("droplet", 11, "currentColor", 2.5)}Diabetes</span>')
        elif d == "hipertensi":
            chips.append(f'<span class="chip chip-pink">{icon("activity", 11, "currentColor", 2.5)}Hipertensi</span>')
        else:
            chips.append(f'<span class="chip chip-teal">{html.escape(d)}</span>')
    return "".join(chips)


# -------------------- Onboarding (pilih peran) --------------------
if "role" not in st.session_state:
    st.session_state.role = None
    st.session_state.patient_id = None
    st.session_state.nama = ""
    st.session_state.rs = None

with st.sidebar:
    st.markdown(f'<h2>{icon("heart", 24, "#2f6bff")} PantauSehat</h2>', unsafe_allow_html=True)
    st.caption("Pemantauan pasien diabetes & hipertensi")
    if st.session_state.role:
        st.markdown(
            f'<span class="chip">{"Pasien" if st.session_state.role == "pasien" else "Tenaga Kesehatan"} · '
            f'{html.escape(st.session_state.nama)}</span>'
            f'<p>{html.escape(st.session_state.rs or "")}</p>',
            unsafe_allow_html=True,
        )
        if st.button("Ganti peran / keluar"):
            st.session_state.role = None
            st.session_state.patient_id = None
            st.session_state.nama = ""
            st.session_state.rs = None
            st.rerun()

if not st.session_state.role:
    st.markdown(
        f'<div class="hero"><div class="bub b1"></div><div class="bub b2"></div>'
        f'<div class="deco">{icon("cross", 50, "rgba(255,255,255,.6)", 1.6)}{icon("activity", 44, "rgba(255,255,255,.6)", 1.6)}</div>'
        '<h1>Selamat datang di PantauSehat</h1>'
        '<p>Pilih peran kamu buat lanjut.</p></div>',
        unsafe_allow_html=True,
    )
    with st.form("f_role"):
        nama = st.text_input("Nama lengkap")
        role = st.radio("Peran", ["Pasien", "Tenaga Kesehatan"], horizontal=True)
        rs = st.selectbox("Rumah sakit", list(KODE_RS), index=None, placeholder="Pilih rumah sakit")
        kode = st.text_input("Kode akses (khusus tenaga kesehatan)", type="password")
        submitted = st.form_submit_button("Lanjut →")
    if submitted:
        if not nama.strip():
            st.warning("Isi nama dulu ya.")
        elif not rs:
            st.warning("Pilih rumah sakit dulu ya.")
        elif role == "Tenaga Kesehatan" and not hmac.compare_digest(kode.encode(), str(KODE_RS[rs]).encode()):
            st.error("Kode akses salah untuk rumah sakit ini.")
        else:
            st.session_state.rs = rs
            st.session_state.nama = nama.strip()
            st.session_state.role = "pasien" if role == "Pasien" else "nakes"
            if st.session_state.role == "pasien":
                pid = f"{slugify(rs)}--{slugify(nama)}"  # data terpisah per RS
                st.session_state.patient_id = pid
                if not get_patient(pid):
                    upsert_patient(pid, nama.strip(), rs=rs)
            st.rerun()
    st.caption(
        "Catatan: di prototipe ini peran & identitas pasien ditentukan dari nama yang diketik sendiri "
        "(belum ada sistem login/akun asli)."
    )
    st.stop()


def render_history(entries):
    if not entries:
        st.caption("Belum ada catatan kesehatan.")
        return
    df = pd.DataFrame(entries)
    df["waktu"] = pd.to_datetime(df["ts"])
    c1, c2 = st.columns(2)
    with c1:
        st.caption("Tren gula darah (mg/dL)")
        if df["glukosa"].notna().sum() >= 2:
            st.line_chart(df.set_index("waktu")[["glukosa"]])
        else:
            st.caption("Belum cukup data buat grafik.")
    with c2:
        st.caption("Tren tekanan darah (mmHg)")
        if df["sistol"].notna().sum() >= 2:
            st.line_chart(df.set_index("waktu")[["sistol", "diastol"]])
        else:
            st.caption("Belum cukup data buat grafik.")

    rows_html = ""
    for e in reversed(entries[-15:]):
        # escape + ganti baris baru supaya catatan tidak merusak tabel
        catatan_txt = "<br>".join(html.escape(e["catatan"] or "").splitlines())
        sg, st_ = status_glukosa(e["glukosa"]), status_tensi(e["sistol"], e["diastol"])
        glukosa_txt = f'{e["glukosa"]:g} mg/dL {badge(sg)}' if e["glukosa"] is not None else "—"
        tensi_txt = f'{e["sistol"]:g}/{e["diastol"]:g} {badge(st_)}' if e["sistol"] is not None and e["diastol"] is not None else "—"
        berat_txt = f'{e["berat"]:g} kg' if e["berat"] is not None else "—"
        rows_html += (
            f'<tr><td>{e["ts"]}</td><td>{glukosa_txt}</td><td>{tensi_txt}</td>'
            f'<td>{berat_txt}</td><td style="color:#6b7fa3">{catatan_txt}</td></tr>'
        )
    st.markdown(
        '<table style="width:100%;border-collapse:collapse;font-size:.88rem">'
        '<thead><tr style="color:#6b7fa3;text-align:left">'
        '<th>Waktu</th><th>Gula darah</th><th>Tekanan darah</th><th>Berat</th><th>Catatan</th></tr></thead>'
        f'<tbody>{rows_html}</tbody></table>',
        unsafe_allow_html=True,
    )


# -------------------- View: Pasien --------------------
if st.session_state.role == "pasien":
    pid = st.session_state.patient_id
    p = get_patient(pid) or {}
    entries = get_entries(pid)

    st.markdown(
        f'<div class="hero"><div class="bub b1"></div><div class="bub b2"></div>'
        f'<div class="deco">{icon("droplet", 46, "rgba(255,255,255,.55)", 1.6)}{icon("pill", 40, "rgba(255,255,255,.55)", 1.6)}</div>'
        f'<div class="hero-top"><div class="hero-avatar">{icon("user", 24, "#fff")}</div>'
        f'<div><h1>Halo, {html.escape(st.session_state.nama)}</h1>'
        '<p>Catat kondisi kesehatanmu biar tenaga kesehatan bisa pantau dari jarak jauh.</p></div></div></div>',
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        st.markdown(
            f'<div class="card-head"><div class="icon-badge ib-blue">{icon("shield", 18)}</div>'
            '<h3>Profil &amp; target kesehatan</h3></div>',
            unsafe_allow_html=True,
        )
        st.markdown('<p class="hint">Diisi sekali, bisa diupdate kapan aja.</p>', unsafe_allow_html=True)
        diag_now = (p.get("diagnosis") or "").split(",") if p.get("diagnosis") else []
        with st.form("f_profil"):
            c1, c2 = st.columns(2)
            usia = c1.number_input("Usia", min_value=0, max_value=120, value=int(p.get("usia") or 0))
            diagnosis = c2.multiselect("Diagnosis", ["diabetes", "hipertensi"], default=diag_now,
                                        format_func=lambda d: "Diabetes" if d == "diabetes" else "Hipertensi")
            c3, c4, c5 = st.columns(3)
            tg = c3.number_input("Target gula darah (mg/dL)", min_value=0.0, value=float(p.get("target_glukosa") or 0))
            ts_ = c4.number_input("Target sistol (mmHg)", min_value=0.0, value=float(p.get("target_sistol") or 0))
            td = c5.number_input("Target diastol (mmHg)", min_value=0.0, value=float(p.get("target_diastol") or 0))
            if st.form_submit_button("Simpan profil"):
                upsert_patient(pid, st.session_state.nama, usia, diagnosis, tg or None, ts_ or None, td or None)
                st.success("Profil tersimpan.")
                st.rerun()

    with st.container(border=True):
        st.markdown(
            f'<div class="card-head"><div class="icon-badge ib-teal">{icon("droplet", 18)}</div>'
            '<h3>Catat kondisi hari ini</h3></div>',
            unsafe_allow_html=True,
        )
        st.markdown('<p class="hint">Isi yang relevan aja, nggak wajib semua.</p>', unsafe_allow_html=True)
        with st.form("f_entry", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            glukosa = c1.number_input("Gula darah (mg/dL)", min_value=0.0, value=0.0)
            sistol = c2.number_input("Sistol (mmHg)", min_value=0.0, value=0.0)
            diastol = c3.number_input("Diastol (mmHg)", min_value=0.0, value=0.0)
            berat = st.number_input("Berat badan (kg)", min_value=0.0, value=0.0, step=0.1)
            catatan = st.text_area("Catatan / keluhan (opsional)")
            if st.form_submit_button("Simpan catatan"):
                add_entry(pid, glukosa or None, sistol or None, diastol or None, berat or None, catatan.strip() or None)
                st.success("Catatan tersimpan.")
                st.rerun()

    with st.container(border=True):
        st.markdown(
            f'<div class="card-head"><div class="icon-badge ib-blue">{icon("activity", 18)}</div>'
            '<h3>Riwayat kamu</h3></div>',
            unsafe_allow_html=True,
        )
        render_history(entries)

# -------------------- View: Tenaga Kesehatan --------------------
else:
    st.markdown(
        f'<div class="hero"><div class="bub b1"></div><div class="bub b2"></div>'
        f'<div class="deco">{icon("shield", 46, "rgba(255,255,255,.55)", 1.6)}{icon("stethoscope", 42, "rgba(255,255,255,.55)", 1.6)}</div>'
        f'<div class="hero-top"><div class="hero-avatar">{icon("stethoscope", 22, "#fff")}</div>'
        f'<div><h1>Dashboard Tenaga Kesehatan</h1>'
        f'<p>Pantau kondisi pasien {html.escape(st.session_state.rs)} dari jarak jauh.</p></div></div></div>',
        unsafe_allow_html=True,
    )
    patients = list_patients(st.session_state.rs)
    sorted_patients = sorted(patients, key=lambda p: (not is_alert(p), ))

    col_left, col_right = st.columns([1, 1.4], gap="large")
    with col_left:
        with st.container(border=True):
            st.markdown(
                f'<div class="card-head"><div class="icon-badge ib-teal">{icon("user", 18)}</div>'
                '<h3>Daftar pasien</h3></div>',
                unsafe_allow_html=True,
            )
            st.markdown('<p class="hint">Yang butuh perhatian muncul duluan.</p>', unsafe_allow_html=True)
            if not sorted_patients:
                st.caption("Belum ada pasien yang terdaftar.")
            for p in sorted_patients:
                last = p.get("last")
                sg = status_glukosa(last["glukosa"]) if last else None
                st_ = status_tensi(last["sistol"], last["diastol"]) if last else None
                badges = f'{badge(sg)} {badge(st_)}' if last else '<span class="badge b-muted">Belum ada data</span>'
                st.markdown(
                    f'<div class="prow{" alert" if is_alert(p) else ""}">'
                    f'<div class="prow-top"><span class="prow-name">{html.escape(p["nama"])}</span>{badges}</div>'
                    f'<div class="prow-meta">{diag_label(p["diagnosis"])} · update terakhir: {p["updated_at"] or "—"}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    with col_right:
        with st.container(border=True):
            if not sorted_patients:
                st.caption("Pilih pasien buat lihat detail & riwayatnya.")
            else:
                nama_terpilih = st.selectbox("Pilih pasien", [p["nama"] for p in sorted_patients])
                sel = next(p for p in sorted_patients if p["nama"] == nama_terpilih)
                st.markdown(f'<h3>{html.escape(sel["nama"])}</h3>', unsafe_allow_html=True)
                st.markdown(
                    f'<p class="hint">Usia {sel["usia"] or "-"} · {diag_label(sel["diagnosis"])} · '
                    f'Target: {sel["target_glukosa"] or "-"} mg/dL, '
                    f'{sel["target_sistol"] or "-"}/{sel["target_diastol"] or "-"} mmHg</p>',
                    unsafe_allow_html=True,
                )
                render_history(get_entries(sel["id"]))

st.divider()
st.caption("Prototype akademik — bukan sistem rekam medis atau keputusan klinis operasional.")
