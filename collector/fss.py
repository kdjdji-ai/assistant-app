"""금융감독원 금융상품통합비교공시(금융상품한눈에) 오픈API 수집기.

인증키: https://finlife.fss.or.kr 에서 '오픈API' 메뉴로 무료 발급.
은행(topFinGrpNo=020000)의 정기예금, 적금, 주택담보대출을 가져온다.
신협·새마을금고와 파킹통장은 이 API에 없으므로 data/*.json 에서 직접 관리한다.
"""
from __future__ import annotations

import requests

BASE = "https://finlife.fss.or.kr/finlifeapi"
BANK_GROUP = "020000"
FINLIFE = "https://finlife.fss.or.kr"

# 공시 회사명에 들어 있는 단어 -> (그룹, 홈페이지). 위에서부터 먼저 맞는 것을 쓴다.
BANKS = [
    ("카카오뱅크", "internet", "https://www.kakaobank.com"),
    ("케이뱅크", "internet", "https://www.kbanknow.com"),
    ("토스뱅크", "internet", "https://www.tossbank.com"),
    ("국민", "bank1", "https://www.kbstar.com"),
    ("신한", "bank1", "https://www.shinhan.com"),
    ("하나", "bank1", "https://www.kebhana.com"),
    ("우리", "bank1", "https://www.wooribank.com"),
    ("농협", "bank1", "https://banking.nonghyup.com"),
    ("기업", "bank1", "https://www.ibk.co.kr"),
    ("스탠다드", "bank1", "https://www.standardchartered.co.kr"),
    ("아이엠", "bank1", "https://www.imbank.co.kr"),
    ("대구", "bank1", "https://www.imbank.co.kr"),
    ("부산", "bank1", "https://www.busanbank.co.kr"),
    ("경남", "bank1", "https://www.knbank.co.kr"),
    ("광주", "bank1", "https://www.kjbank.com"),
    ("전북", "bank1", "https://www.jbbank.co.kr"),
    ("제주", "bank1", "https://www.e-jejubank.com"),
    ("수협", "bank1", "https://www.suhyup-bank.com"),
    ("산업", "bank1", "https://www.kdb.co.kr"),
]


class FssError(RuntimeError):
    pass


def bank_info(name: str) -> tuple[str, str]:
    for key, group, url in BANKS:
        if key in name:
            return group, url
    return "bank1", FINLIFE


def clean_name(name: str) -> str:
    for junk in ("주식회사", "(주)", "㈜"):
        name = name.replace(junk, "")
    return " ".join(name.split())


def _fetch(endpoint: str, key: str) -> tuple[list, list]:
    base, opts, page = [], [], 1
    while True:
        r = requests.get(
            f"{BASE}/{endpoint}",
            params={"auth": key, "topFinGrpNo": BANK_GROUP, "pageNo": page},
            timeout=20,
        )
        r.raise_for_status()
        res = (r.json() or {}).get("result") or {}
        err = str(res.get("err_cd") or "000")
        if err != "000":
            raise FssError(f"{endpoint}: {err} {res.get('err_msg', '')}".strip())
        base += res.get("baseList") or []
        opts += res.get("optionList") or []
        max_page = int(res.get("max_page_no") or 1)
        if page >= max_page:
            return base, opts
        page += 1


def _num(v):
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


def _short(text: str | None, n: int = 60) -> str:
    if not text:
        return ""
    line = " ".join(str(text).split())
    return line if len(line) <= n else line[: n - 1] + "…"


def fetch_deposit_like(key: str, kind: str, term: str = "12") -> list[dict]:
    """kind: 'deposit'(정기예금) 또는 'savings'(적금). term 개월 옵션의 최고금리 기준."""
    endpoint = "depositProductsSearch.json" if kind == "deposit" else "savingProductsSearch.json"
    base, opts = _fetch(endpoint, key)
    rows = {b.get("fin_prdt_cd"): b for b in base}
    best: dict[str, dict] = {}
    for o in opts:
        if str(o.get("save_trm")) != term:
            continue
        code = o.get("fin_prdt_cd")
        mx, bs = _num(o.get("intr_rate2")), _num(o.get("intr_rate"))
        if code not in rows or mx is None:
            continue
        if code not in best or mx > best[code]["max"]:
            best[code] = {"max": mx, "base": bs if bs is not None else mx}
    out = []
    for code, rate in best.items():
        b = rows[code]
        inst = clean_name(b.get("kor_co_nm", ""))
        group, url = bank_info(inst)
        out.append({
            "kind": kind, "group": group, "inst": inst,
            "product": b.get("fin_prdt_nm", ""),
            "max": rate["max"], "base": rate["base"], "delta": 0,
            "region": None, "cond": _short(b.get("spcl_cnd")),
            "join": b.get("join_way", ""), "url": url, "code": code, "src": "fss", "auto": True,
        })
    out.sort(key=lambda p: p["max"], reverse=True)
    return out


def fetch_mortgages(key: str) -> list[dict]:
    """주택담보대출(아파트) 은행별 최저~최고 금리."""
    base, opts = _fetch("mortgageLoanProductsSearch.json", key)
    names = {b.get("fin_prdt_cd"): clean_name(b.get("kor_co_nm", "")) for b in base}
    agg: dict[str, dict] = {}
    for o in opts:
        if "아파트" not in str(o.get("mrtg_type_nm", "아파트")):
            continue
        inst = names.get(o.get("fin_prdt_cd"))
        lo, hi = _num(o.get("lend_rate_min")), _num(o.get("lend_rate_max"))
        if not inst or lo is None:
            continue
        a = agg.setdefault(inst, {"min": lo, "max": hi or lo, "types": set()})
        a["min"] = min(a["min"], lo)
        a["max"] = max(a["max"], hi or lo)
        if o.get("lend_rate_type_nm"):
            a["types"].add(o["lend_rate_type_nm"])
    out = []
    for inst, a in agg.items():
        group, url = bank_info(inst)
        out.append({
            "group": group, "inst": inst, "type": "/".join(sorted(a["types"])) or "아파트",
            "min": a["min"], "max": a["max"], "note": "아파트 담보 기준", "url": url, "src": "fss", "auto": True,
        })
    out.sort(key=lambda m: m["min"])
    return out
