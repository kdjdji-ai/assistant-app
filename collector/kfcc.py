"""새마을금고 금고별 금리 수집기 (새마을금고중앙회 '금고위치(금리) 안내' 페이지).

공식 API가 아니라 공개 웹페이지를 읽기 때문에, 사이트 구조가 바뀌면 실패할 수 있다.
실패하면 update.py 가 기존 데이터를 그대로 둔다.
참고한 구조: list.do?r1=<시도>&r2=<시군구> 의 금고 목록, goods_19.do?OPEN_TRMID=<금고코드>&gubuncode=<상품구분>
"""
from __future__ import annotations

import re
import time

import requests
from bs4 import BeautifulSoup

BASE = "https://www.kfcc.co.kr/map"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
}
GUBUN = {"deposit": 13, "savings": 14}  # 13 거치식(정기예탁금), 14 적립식(정기적금)
SITE = "https://www.kfcc.co.kr/map/main.do"


class KfccError(RuntimeError):
    pass


def list_branches(r1: str, r2: str) -> list[dict]:
    r = requests.get(f"{BASE}/list.do", params={"r1": r1, "r2": r2}, headers=HEADERS, timeout=20)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    seen, out = set(), []
    for tr in soup.select("tr[id]"):
        data = {sp.get("title"): sp.get_text(strip=True) for sp in tr.select("span[title]")}
        code = data.get("gmgoCd")
        if not code or code in seen:
            continue
        seen.add(code)
        out.append({"code": code, "name": data.get("gmgoNm") or data.get("name") or code, "r1": r1, "r2": r2})
    if not out:
        raise KfccError(f"{r1} {r2}: 금고 목록을 찾지 못했어요(페이지 구조 변경 가능)")
    return out


def _parse_rates(html: str, months: int = 12) -> list[tuple[str, float]]:
    soup = BeautifulSoup(html, "html.parser")
    found = []
    for wrap in soup.select(".tblWrap"):
        title_el = wrap.select_one(".tbl-tit")
        title = title_el.get_text(" ", strip=True) if title_el else "상품"
        best = None
        for tr in wrap.select("#divTmp1 tbody tr"):
            tds = tr.find_all("td")
            if len(tds) < 2:
                continue
            m = re.search(r"(\d+)", tds[-2].get_text())
            v = re.search(r"(\d+(?:\.\d+)?)", tds[-1].get_text().replace("연", ""))
            if m and v and int(m.group(1)) == months:
                best = float(v.group(1))
        if best is not None:
            found.append((re.sub(r"\s*<.*?>\s*", "", title).strip(), best))
    return found


def fetch_city(r1: str, r2: str, kinds=("deposit", "savings"), delay: float = 0.4) -> list[dict]:
    products = []
    for b in list_branches(r1, r2):
        name = b["name"] if b["name"].endswith("새마을금고") else f"{b['name']}새마을금고"
        for kind in kinds:
            try:
                r = requests.get(f"{BASE}/goods_19.do",
                                 params={"OPEN_TRMID": b["code"], "gubuncode": GUBUN[kind]},
                                 headers=HEADERS, timeout=20)
                r.raise_for_status()
            except requests.RequestException:
                continue
            rates = _parse_rates(r.text)
            if rates:
                title, rate = max(rates, key=lambda x: x[1])
                products.append({
                    "kind": kind, "group": "mg", "inst": name, "product": title,
                    "max": round(rate, 2), "base": round(rate, 2), "delta": 0,
                    "region": f"{r1} {r2}", "cond": "금고 공시 기본이율 · 12개월",
                    "url": SITE, "src": "kfcc", "auto": True,
                })
            time.sleep(delay)
    if not products:
        raise KfccError(f"{r1} {r2}: 금리를 읽지 못했어요")
    return products
