"""COFIX 수집기 (전국은행연합회 소비자포털 공시 페이지).

공개 웹페이지의 표를 읽는다. 표 머리글에서 '신규취급액', '잔액', '신잔액' 열을 찾아
가장 최근 월의 값을 돌려준다. 구조가 바뀌면 KfbError 를 내고, update.py 는 기존 값을 유지한다.
"""
from __future__ import annotations

import re

import requests
from bs4 import BeautifulSoup

URLS = [
    "https://portal.kfb.or.kr/fingoods/cofix.php",
]
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}


class KfbError(RuntimeError):
    pass


def _num(text: str):
    m = re.search(r"(\d+\.\d+)", text)
    return float(m.group(1)) if m else None


def _ym(text: str):
    m = re.search(r"(20\d{2})\s*[.\-/년]\s*(\d{1,2})", text)
    return f"{m.group(1)}-{int(m.group(2)):02d}" if m else None


def fetch_latest() -> dict:
    last_err = None
    for url in URLS:
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            r.raise_for_status()
            r.encoding = r.apparent_encoding or r.encoding
            soup = BeautifulSoup(r.text, "html.parser")
            for table in soup.find_all("table"):
                header = [c.get_text(" ", strip=True) for c in table.find_all("th")]
                if not header:
                    continue
                joined = " ".join(header)
                if "신규" not in joined or "잔액" not in joined:
                    continue
                idx = {}
                for i, h in enumerate(header):
                    if "신규" in h and "new" not in idx:
                        idx["new"] = i
                    elif "신잔액" in h and "newbal" not in idx:
                        idx["newbal"] = i
                    elif "잔액" in h and "bal" not in idx:
                        idx["bal"] = i
                rows = []
                for tr in table.find_all("tr"):
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
                    if len(cells) < 3:
                        continue
                    ym = _ym(cells[0])
                    if not ym:
                        continue
                    vals = {k: _num(cells[i]) if i < len(cells) else None for k, i in idx.items()}
                    if vals.get("new") is not None:
                        rows.append((ym, vals))
                if rows:
                    rows.sort(key=lambda x: x[0], reverse=True)
                    ym, vals = rows[0]
                    if not (0.5 < vals["new"] < 10):
                        continue
                    return {"month": ym, "new": vals.get("new"), "bal": vals.get("bal"), "newbal": vals.get("newbal"), "url": url}
            last_err = KfbError("COFIX 표를 찾지 못했어요(페이지 구조 변경 가능)")
        except requests.RequestException as e:
            last_err = e
    raise KfbError(str(last_err))
