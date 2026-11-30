"""종합 관리 비서 - Streamlit 진입점.

data/*.json 을 읽어 web/index.html 에 넣어 보여준다.
'데이터 수동 갱신' 버튼은 collector.update.run_update 를 바로 실행한다.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import streamlit as st

from collector.update import run_update

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
WEB = ROOT / "web" / "index.html"
KEYS = ("home", "cards", "rates", "loans", "shopping", "travel")
APP_HEIGHT = 880

st.set_page_config(page_title="종합 관리 비서", page_icon="🗂️", layout="centered")
st.markdown(
    """
    <style>
      .block-container {max-width: 580px; padding-top: 1.2rem; padding-bottom: 0.5rem;}
      iframe {border-radius: 16px;}
    </style>
    """,
    unsafe_allow_html=True,
)


def secret(name: str, default=None):
    try:
        return st.secrets.get(name, default)
    except Exception:  # secrets.toml 이 없을 때
        return default


def data_version() -> tuple:
    return tuple((DATA_DIR / f"{k}.json").stat().st_mtime if (DATA_DIR / f"{k}.json").exists() else 0 for k in KEYS)


@st.cache_data(show_spinner=False)
def load_data(_version: tuple) -> dict:
    out = {}
    for k in KEYS:
        path = DATA_DIR / f"{k}.json"
        try:
            out[k] = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            out[k] = None
    return out


def profile_from_secrets():
    prof = secret("profile")
    if not prof:
        return None
    prof = dict(prof)
    prof["children"] = [dict(c) for c in prof.get("children", [])]
    return prof


def as_script_json(value) -> str:
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def fmt_updated(iso: str | None) -> str:
    if not iso:
        return "기록 없음"
    try:
        return datetime.fromisoformat(iso).strftime("%Y.%m.%d %H:%M")
    except ValueError:
        return iso


data = load_data(data_version())

col_info, col_btn = st.columns([3, 2], vertical_alignment="center")
with col_info:
    updated = max((d or {}).get("updatedAt", "") for d in data.values())
    st.caption(f"마지막 갱신 {fmt_updated(updated)} · 매일 05:00 자동 갱신")
with col_btn:
    if st.button("데이터 수동 갱신", type="primary"):
        with st.spinner("금리·대출·COFIX를 가져오는 중…"):
            cities = [c.strip() for c in str(secret("KFCC_CITIES", "안양시")).split(",") if c.strip()]
            result = run_update(DATA_DIR, secret("FSS_API_KEY"), secret("KFCC_REGION", "경기"), cities)
        st.cache_data.clear()
        st.session_state["refresh_result"] = result
        st.rerun()

result = st.session_state.pop("refresh_result", None)
if result:
    text = " · ".join(result["messages"])
    (st.success if result["ok"] else st.warning)(text)

inject = (
    "<script>"
    f"window.__APP_DATA__={as_script_json(data)};"
    f"window.__APP_PROFILE__={as_script_json(profile_from_secrets())};"
    "</script>"
)
html = WEB.read_text(encoding="utf-8").replace("<!--APP_DATA-->", inject, 1)
if hasattr(st, "iframe"):  # Streamlit 1.5x 이상
    st.iframe(html, height=APP_HEIGHT)
else:
    import streamlit.components.v1 as components

    components.html(html, height=APP_HEIGHT, scrolling=True)
