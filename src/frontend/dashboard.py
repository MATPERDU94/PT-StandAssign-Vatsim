import os
import re
import time
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

# ==========================================
# CONFIGURAÇÕES DA PÁGINA
# ==========================================
st.set_page_config(page_title="LPPR Stand Manager", page_icon="🛬", layout="wide")

# Subir da pasta 'frontend' para a raiz do projeto
BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"

# Em modo de teste (python3 run.py --teste) mostra as atribuições de teste
MODO_TESTE = os.environ.get("LPPR_MODO_TESTE") == "1"
ATTR_FILE = DATA_DIR / ("lppr_atribuicoes_teste.csv" if MODO_TESTE else "lppr_atribuicoes.csv")
OCCUPANCY_FILE = DATA_DIR / "lppr_stands_ocupacao.csv"
STANDS_FILE = DATA_DIR / "lppr_stands.csv"

REFRESH_SECONDS = 10

METAR_URL = "https://metar.vatsim.net/LPPR"
METAR_TTL_SECONDS = 60

# Versões recentes do Streamlit usam width="stretch"; as antigas use_container_width=True
_ST_VERSION = tuple(int(x) for x in re.findall(r"\d+", st.__version__)[:2])
STRETCH = {"width": "stretch"} if _ST_VERSION >= (1, 46) else {"use_container_width": True}

STATUS_COLORS = {
    "ATRIBUIDO": "#f5a524",
    "SEM STAND": "#f31260",
    "DESCONECTADO": "#7c8594",
    "OCUPADO": "#f31260",
    "LIVRE": "#17c964",
}


# ==========================================
# ESTILO (CSS)
# ==========================================
st.markdown(
    """
    <style>
    .block-container { padding-top: 2rem; padding-bottom: 2rem; max-width: 1400px; }
    #MainMenu, footer { visibility: hidden; }

    .hero {
        background: linear-gradient(120deg, #0b2a4a 0%, #0f4c81 55%, #1b6ca8 100%);
        border-radius: 18px; padding: 1.6rem 2rem; color: #fff;
        display: flex; justify-content: space-between; align-items: center;
        box-shadow: 0 10px 30px rgba(11, 42, 74, .25); margin-bottom: 1.4rem;
    }
    .hero .eyebrow { font-size: .8rem; letter-spacing: .14em; text-transform: uppercase;
                     opacity: .75; font-weight: 600; }
    .hero h1 { color: #fff; font-size: 2.3rem; margin: .15rem 0 0 0; padding: 0; font-weight: 800;
               line-height: 1.15; letter-spacing: -.01em; }
    .hero .place { margin: .3rem 0 0 0; font-size: 1.15rem; font-weight: 600; color: #cfe4ff; }
    .hero .place .vatsim {
        display: inline-block; margin-left: .4rem; padding: .1rem .55rem; border-radius: 6px;
        background: #fff; color: #0f4c81; font-size: .8rem; font-weight: 800; letter-spacing: .06em;
        vertical-align: 2px;
    }

    .metar {
        display: flex; align-items: center; gap: 1rem; flex-wrap: wrap;
        background: var(--secondary-background-color); border: 1px solid rgba(128,128,128,.18);
        border-left: 4px solid #1b6ca8; border-radius: 12px; padding: .7rem 1rem; margin-bottom: 1rem;
    }
    .metar .tag { font-size: .72rem; font-weight: 800; letter-spacing: .12em; color: #6fb3ff; }
    .metar .raw { font-family: ui-monospace, Menlo, monospace; font-size: .95rem; flex: 1 1 420px; }
    .metar .chips { display: flex; gap: .4rem; flex-wrap: wrap; }
    .metar .chip { font-size: .78rem; padding: .2rem .6rem; border-radius: 999px;
                   background: rgba(27,108,168,.18); white-space: nowrap; }
    .metar.erro { border-left-color: #7c8594; opacity: .8; }
    .hero .place .teste {
        background: #f5a524; color: #1a1300; font-size: .72rem; font-weight: 800;
        padding: .15rem .55rem; border-radius: 6px; letter-spacing: .08em; vertical-align: middle;
        margin-left: .3rem;
    }
    .hero .clock { text-align: right; }
    .hero .clock .time { font-family: ui-monospace, Menlo, monospace; font-size: 2rem; font-weight: 600; }
    .hero .clock .label { font-size: .75rem; letter-spacing: .12em; opacity: .7; text-transform: uppercase; }
    .live {
        display: inline-flex; align-items: center; gap: .45rem; margin-top: .6rem;
        background: rgba(255,255,255,.12); padding: .25rem .7rem; border-radius: 999px; font-size: .78rem;
    }
    .live .dot {
        width: 8px; height: 8px; border-radius: 50%; background: #17c964;
        box-shadow: 0 0 0 0 rgba(23,201,100,.7); animation: pulse 1.8s infinite;
    }
    @keyframes pulse {
        0% { box-shadow: 0 0 0 0 rgba(23,201,100,.7); }
        70% { box-shadow: 0 0 0 8px rgba(23,201,100,0); }
        100% { box-shadow: 0 0 0 0 rgba(23,201,100,0); }
    }

    .kpi {
        background: var(--secondary-background-color); border-radius: 14px;
        padding: 1rem 1.2rem; border: 1px solid rgba(128,128,128,.15); height: 100%;
    }
    .kpi .label { font-size: .78rem; text-transform: uppercase; letter-spacing: .08em; opacity: .65; }
    .kpi .value { font-size: 2rem; font-weight: 700; line-height: 1.2; margin-top: .2rem; }
    .kpi .sub { font-size: .8rem; opacity: .6; }
    .kpi .bar { height: 6px; border-radius: 3px; background: rgba(128,128,128,.2); margin-top: .5rem; overflow: hidden; }
    .kpi .bar > div { height: 100%; border-radius: 3px; }

    .section-title { font-size: 1.1rem; font-weight: 650; margin: .3rem 0 .7rem 0; }

    .stand-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(78px, 1fr)); gap: 8px; }
    .stand {
        border-radius: 10px; padding: .45rem .5rem; text-align: center;
        border: 1px solid; font-size: .8rem; line-height: 1.25;
    }
    .stand .id { font-weight: 700; font-size: .95rem; }
    .stand .cs { font-family: ui-monospace, Menlo, monospace; font-size: .72rem; opacity: .9;
                 white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .stand.livre { background: rgba(23,201,100,.10); border-color: rgba(23,201,100,.45); }
    .stand.ocupado { background: rgba(243,18,96,.12); border-color: rgba(243,18,96,.55); }
    .stand.reservado { background: rgba(245,165,36,.14); border-color: rgba(245,165,36,.6); }

    .legend { display: flex; gap: 1rem; font-size: .8rem; opacity: .8; margin: .2rem 0 .8rem 0; flex-wrap: wrap; }
    .legend span::before {
        content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 3px;
        margin-right: .35rem; vertical-align: -1px; background: var(--c);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# DADOS
# ==========================================
def load_data(filepath):
    """Lê um CSV com segurança (devolve DataFrame vazio se falhar)."""
    if not filepath.exists():
        return pd.DataFrame()
    try:
        df = pd.read_csv(filepath, skipinitialspace=True, comment="#",
                         keep_default_na=False, na_values=[""])
        df.columns = df.columns.str.strip()
        for col in df.select_dtypes(include=["object", "string"]).columns:
            df[col] = df[col].str.strip()
        return df
    except Exception:
        return pd.DataFrame()


def dms_to_decimal(value):
    """Converte 'N41 14 01.59' / 'W008 40 17.17' para graus decimais."""
    match = re.match(r"([NSEW])\s*(\d+)\s+(\d+)\s+([\d.]+)", str(value).strip())
    if not match:
        return None
    hemi, deg, minutes, sec = match.groups()
    dec = int(deg) + int(minutes) / 60 + float(sec) / 3600
    return -dec if hemi in "SW" else dec


@st.cache_data(ttl=METAR_TTL_SECONDS, show_spinner=False)
def fetch_metar():
    """Vai buscar o METAR do LPPR à VATSIM (em cache durante METAR_TTL_SECONDS)."""
    try:
        r = requests.get(METAR_URL, timeout=5)
        r.raise_for_status()
        text = r.text.strip()
        return text or None
    except requests.RequestException:
        return None


def metar_chips(metar):
    """Extrai vento, visibilidade, temperatura e QNH do METAR em texto."""
    chips = []
    wind = re.search(r"\b(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?KT\b", metar)
    if wind:
        direc = "Variável" if wind.group(1) == "VRB" else f"{wind.group(1)}°"
        gust = f" G{int(wind.group(3))}" if wind.group(3) else ""
        chips.append(f"💨 {direc} / {int(wind.group(2))}{gust} kt")
    if "CAVOK" in metar:
        chips.append("👁️ CAVOK")
    else:
        vis = re.search(r"KT\S*\s+(?:\d{3}V\d{3}\s+)?(\d{4})\b", metar)
        if vis:
            v = int(vis.group(1))
            chips.append("👁️ ≥10 km" if v == 9999 else f"👁️ {v} m")
    temp = re.search(r"\b(M?\d{2})/(M?\d{2})\b", metar)
    if temp:
        t, d = (x.replace("M", "-") for x in temp.groups())
        chips.append(f"🌡️ {int(t)}°C / {int(d)}°C")
    qnh = re.search(r"\bQ(\d{4})\b", metar)
    if qnh:
        chips.append(f"⏱️ QNH {qnh.group(1)}")
    return chips


def render_metar():
    metar = fetch_metar()
    if not metar:
        st.markdown(
            '<div class="metar erro"><span class="tag">METAR LPPR</span>'
            '<span class="raw">Indisponível de momento</span></div>',
            unsafe_allow_html=True,
        )
        return
    chips = "".join(f'<span class="chip">{escape(c)}</span>' for c in metar_chips(metar))
    st.markdown(
        f'<div class="metar"><span class="tag">METAR</span>'
        f'<span class="raw">{escape(metar)}</span><div class="chips">{chips}</div></div>',
        unsafe_allow_html=True,
    )


def kpi(label, value, sub="", pct=None, color="#1b6ca8"):
    bar = '<div class="bar" style="visibility:hidden"></div>'
    if pct is not None:
        bar = f'<div class="bar"><div style="width:{pct:.0f}%;background:{color}"></div></div>'
    return (
        f'<div class="kpi"><div class="label">{label}</div>'
        f'<div class="value">{value}</div><div class="sub">{sub}</div>{bar}</div>'
    )


def color_status(value):
    color = STATUS_COLORS.get(str(value).upper())
    return f"color: {color}; font-weight: 600" if color else ""


# ==========================================
# INTERFACE VISUAL
# ==========================================
def render_dashboard():
    df_attr = load_data(ATTR_FILE)
    df_occ = load_data(OCCUPANCY_FILE)
    df_stands = load_data(STANDS_FILE)

    now = datetime.now(timezone.utc)

    # --- METAR ---
    render_metar()

    # --- Cabeçalho ---
    badge_teste = '<span class="teste">MODO TESTE</span>' if MODO_TESTE else ""
    st.markdown(
        f"""
        <div class="hero">
          <div>
            <div class="eyebrow">🛬 LPPR · Gestão de Stands</div>
            <h1>Aeroporto Francisco Sá Carneiro</h1>
            <div class="place">Porto <span class="vatsim">VATSIM</span>{badge_teste}</div>
            <div class="live"><span class="dot"></span> Em direto · atualiza a cada {REFRESH_SECONDS}s</div>
          </div>
          <div class="clock">
            <div class="label">Hora UTC</div>
            <div class="time">{now:%H:%M:%S}Z</div>
            <div class="label">{now:%d %b %Y}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- Indicadores ---
    n_atribuidos = int((df_attr["status"] == "ATRIBUIDO").sum()) if not df_attr.empty else 0
    n_sem_stand = int((df_attr["status"] == "SEM STAND").sum()) if not df_attr.empty else 0
    n_chegadas = len(df_attr)
    total_stands = len(df_occ) if not df_occ.empty else len(df_stands)
    n_ocupados = int((df_occ["status"] == "OCUPADO").sum()) if not df_occ.empty else 0
    n_livres = max(total_stands - n_ocupados - n_atribuidos, 0)
    pct_occ = (n_ocupados / total_stands * 100) if total_stands else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(kpi("Chegadas", n_chegadas, "voos com destino LPPR"), unsafe_allow_html=True)
    k2.markdown(kpi("Stands atribuídos", n_atribuidos, f"{n_sem_stand} sem stand disponível",
                    color="#f5a524"), unsafe_allow_html=True)
    k3.markdown(kpi("Ocupação do Aeroporto", f"{n_ocupados} / {total_stands}",
                    f"{pct_occ:.0f}% dos stands ocupados", pct=pct_occ, color="#f31260"),
                unsafe_allow_html=True)
    k4.markdown(kpi("Stands livres", n_livres, "sem avião nem reserva",
                    pct=(n_livres / total_stands * 100) if total_stands else 0, color="#17c964"),
                unsafe_allow_html=True)

    st.write("")

    col1, col2 = st.columns([5, 6], gap="large")

    # --- Atribuições de chegadas ---
    with col1:
        st.markdown('<div class="section-title">📋 Atribuições de Chegadas</div>', unsafe_allow_html=True)
        if not df_attr.empty:
            cols = [c for c in ["callsign", "icao", "categoria", "stand_atribuido", "status", "match"]
                    if c in df_attr.columns]
            view = df_attr[cols]
            st.dataframe(
                view.style.map(color_status, subset=["status"]),
                **STRETCH,
                hide_index=True,
                column_config={
                    "callsign": st.column_config.TextColumn("Callsign"),
                    "icao": st.column_config.TextColumn("Avião"),
                    "categoria": st.column_config.TextColumn("Cat."),
                    "stand_atribuido": st.column_config.TextColumn("Stand"),
                    "status": st.column_config.TextColumn("Estado"),
                    "match": st.column_config.TextColumn("Critério"),
                },
            )
        else:
            st.info("Nenhuma atribuição ativa no momento.")

        st.markdown('<div class="section-title">🅿️ Estado dos Stands (Físico)</div>', unsafe_allow_html=True)
        if not df_occ.empty:
            df_ocupados = df_occ[df_occ["status"] == "OCUPADO"]
            if not df_ocupados.empty:
                st.dataframe(
                    df_ocupados[["stand", "callsign", "distancia_metros"]],
                    **STRETCH,
                    hide_index=True,
                    column_config={
                        "stand": st.column_config.TextColumn("Stand"),
                        "callsign": st.column_config.TextColumn("Ocupado por"),
                        "distancia_metros": st.column_config.NumberColumn("Distância", format="%.1f m"),
                    },
                )
            else:
                st.success("Todos os stands estão livres no simulador!")
        else:
            st.info("A aguardar dados do sensor de ocupação...")

    # --- Mapa / grelha de stands ---
    with col2:
        st.markdown('<div class="section-title">🗺️ Plano de Stands</div>', unsafe_allow_html=True)

        stand_ids = (df_occ["stand"].tolist() if not df_occ.empty
                     else df_stands["stand"].tolist() if not df_stands.empty else [])

        if not stand_ids:
            st.info("Lista de stands indisponível.")
            return

        occupied = {}
        if not df_occ.empty:
            for _, r in df_occ[df_occ["status"] == "OCUPADO"].iterrows():
                occupied[r["stand"]] = r.get("callsign", "")
        reserved = {}
        if not df_attr.empty:
            for _, r in df_attr[df_attr["status"] == "ATRIBUIDO"].iterrows():
                reserved[r["stand_atribuido"]] = r["callsign"]
        categories = {}
        if not df_stands.empty and "aircraft_category" in df_stands.columns:
            categories = dict(zip(df_stands["stand"], df_stands["aircraft_category"].fillna("")))

        tab_grid, tab_map = st.tabs(["Grelha", "Mapa"])

        with tab_grid:
            st.markdown(
                '<div class="legend">'
                '<span style="--c:#17c964">Livre</span>'
                '<span style="--c:#f5a524">Reservado (chegada)</span>'
                '<span style="--c:#f31260">Ocupado</span>'
                "</div>",
                unsafe_allow_html=True,
            )
            tiles = []
            for sid in stand_ids:
                if sid in occupied:
                    cls, detail = "ocupado", occupied[sid] or "ocupado"
                elif sid in reserved:
                    cls, detail = "reservado", reserved[sid]
                else:
                    cls, detail = "livre", f"Cat. {categories.get(sid) or '—'}"
                tiles.append(
                    f'<div class="stand {cls}" title="{escape(str(sid))}: {escape(str(detail))}">'
                    f'<div class="id">{escape(str(sid))}</div>'
                    f'<div class="cs">{escape(str(detail))}</div></div>'
                )
            st.markdown(f'<div class="stand-grid">{"".join(tiles)}</div>', unsafe_allow_html=True)

        with tab_map:
            if df_stands.empty or "latitude" not in df_stands.columns:
                st.info("Coordenadas dos stands indisponíveis.")
            else:
                pts = df_stands[["stand"]].copy()
                pts["lat"] = df_stands["latitude"].map(dms_to_decimal)
                pts["lon"] = df_stands["longitude"].map(dms_to_decimal)
                pts = pts.dropna()

                def point_color(sid):
                    if sid in occupied:
                        return "#f31260"
                    if sid in reserved:
                        return "#f5a524"
                    return "#17c964"

                pts["color"] = pts["stand"].map(point_color)
                st.map(pts, latitude="lat", longitude="lon", color="color", size=12)


# Atualização automática: com st.fragment só a área do dashboard é redesenhada
# (sem piscar a página toda). Em versões antigas do Streamlit usa-se o rerun clássico.
if hasattr(st, "fragment"):
    st.fragment(run_every=REFRESH_SECONDS)(render_dashboard)()
else:
    render_dashboard()
    time.sleep(REFRESH_SECONDS)
    st.rerun()
