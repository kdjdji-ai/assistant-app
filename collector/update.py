"""data/*.json 갱신. GitHub Actions(매일 05:00 KST)와 Streamlit '수동 갱신' 버튼이 함께 쓴다.

자동 수집
  - 은행·인터넷은행 예금/적금, 주택담보대출: 금감원 오픈API (FSS_API_KEY 필요)
  - 새마을금고 금고별 예금/적금: 새마을금고중앙회 공개 페이지 (KFCC_REGION, KFCC_CITIES)
  - COFIX: 은행연합회 공개 페이지
직접 관리 (JSON 수정 또는 Claude에게 요청)
  - 신협, 파킹통장, 정책대출 기준, 카드, 쇼핑, 항공
각 출처는 따로 갱신되고, 실패한 출처는 이전 값을 그대로 둔다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import cofix, fss, kfcc

KST = dt.timezone(dt.timedelta(hours=9))
DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def now_iso() -> str:
    return dt.datetime.now(KST).isoformat(timespec="seconds")


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def src_of(item: dict) -> str:
    return item.get("src") or ("fss" if item.get("auto") else "manual")


def replaced_by(item: dict, src: str) -> bool:
    """새로 받은 src 데이터가 이 항목을 대신하는지."""
    if src_of(item) == src:
        return True
    if src_of(item) != "manual" or item.get("kind") not in ("deposit", "savings"):
        return False
    if src == "fss":
        return item.get("group") in ("bank1", "internet")
    if src == "kfcc":
        return item.get("group") == "mg"
    return False


def _change(p: dict, label: str) -> dict:
    d = p["delta"]
    return {"session": "rates", "auto": True, "title": f"{p['inst']} {label} 금리 변경",
            "detail": f"{p['product']} · 연 {p['max']:.2f}%",
            "badge": f"{'▲' if d > 0 else '▼'} {abs(d):.2f}%p", "dir": "up" if d > 0 else "down", "_size": abs(d)}


def update_rates(data_dir: Path, key: str | None, region: str, cities: list[str], log: list[str]) -> tuple[list, bool]:
    path = data_dir / "rates.json"
    old = load(path)
    products = old.get("products", [])
    prev = {(p.get("kind"), p.get("inst"), p.get("product")): p.get("max") for p in products}
    changes, ok = [], True

    fetched: dict[str, list] = {}
    if key:
        try:
            fetched["fss"] = fss.fetch_deposit_like(key, "deposit")[:20] + fss.fetch_deposit_like(key, "savings")[:20]
            log.append(f"은행 예금·적금 {len(fetched['fss'])}건")
        except Exception as e:
            ok = False
            log.append(f"은행 예금·적금 실패: {e}")
    else:
        log.append("FSS_API_KEY 없음: 은행 금리 건너뜀")
    if cities:
        got = []
        for city in cities:
            try:
                got += kfcc.fetch_city(region, city)
            except Exception as e:
                log.append(f"새마을금고 {city} 실패: {e}")
        if got:
            fetched["kfcc"] = got
            log.append(f"새마을금고 {len(got)}건")
        else:
            ok = False

    for src, fresh in fetched.items():
        for p in fresh:
            before = prev.get((p["kind"], p["inst"], p["product"]))
            if before is not None:
                p["delta"] = round(p["max"] - before, 2)
                if abs(p["delta"]) >= 0.01:
                    changes.append(_change(p, "예금" if p["kind"] == "deposit" else "적금"))
        products = [p for p in products if not replaced_by(p, src)] + fresh

    if fetched:
        old.update({"products": products, "updatedAt": now_iso(),
                    "sample": any(p.get("sample") for p in products)})
        save(path, old)
    return changes, ok


def update_loans(data_dir: Path, key: str | None, log: list[str]) -> tuple[list, bool]:
    path = data_dir / "loans.json"
    old = load(path)
    changes, ok, touched = [], True, False

    if key:
        try:
            prev = {m.get("inst"): m.get("min") for m in old.get("mortgages", [])}
            fresh = fss.fetch_mortgages(key)
            for m in fresh:
                before = prev.get(m["inst"])
                if before is not None and abs(m["min"] - before) >= 0.01:
                    d = round(m["min"] - before, 2)
                    changes.append({"session": "loans", "auto": True, "title": f"{m['inst']} 주담대 최저금리 변경",
                                    "detail": f"연 {m['min']:.2f}~{m['max']:.2f}%", "badge": f"{'▲' if d > 0 else '▼'} {abs(d):.2f}%p",
                                    "dir": "up" if d > 0 else "down", "_size": abs(d)})
            old["mortgages"] = fresh + [m for m in old.get("mortgages", []) if src_of(m) == "manual" and m.get("group") in ("shinhyup", "mg")]
            touched = True
            log.append(f"주담대 {len(fresh)}개 은행")
        except Exception as e:
            ok = False
            log.append(f"주담대 실패: {e}")

    try:
        c = cofix.fetch_latest()
        cur = old.get("cofix") or {}
        hist = list(cur.get("history") or [])
        last_month = cur.get("month")
        if c["month"] != last_month and (last_month is None or c["month"] > last_month):
            def diff(a, b):
                return round(a - b, 2) if a is not None and b is not None else 0
            y, m = c["month"].split("-")
            cur.update({"month": c["month"], "monthLabel": f"{y}년 {int(m)}월분",
                        "dNew": diff(c["new"], cur.get("newAmt")), "dBal": diff(c["bal"], cur.get("balance")),
                        "dNewBal": diff(c["newbal"], cur.get("newBalance")),
                        "newAmt": c["new"], "balance": c["bal"] or cur.get("balance"),
                        "newBalance": c["newbal"] or cur.get("newBalance"),
                        "history": (hist + [c["new"]])[-12:], "sample": False})
            old["cofix"] = cur
            touched = True
            changes.append({"session": "loans", "auto": True, "title": f"COFIX {cur['monthLabel']} {c['new']:.2f}%",
                            "detail": "신규취급액 기준", "badge": f"{'▲' if cur['dNew'] >= 0 else '▼'} {abs(cur['dNew']):.2f}%p",
                            "dir": "up" if cur["dNew"] > 0 else "down", "_size": 1})
            log.append(f"COFIX {c['month']} 반영")
        else:
            log.append("COFIX 변경 없음")
    except Exception as e:
        log.append(f"COFIX 자동 수집 실패(기존 값 유지): {e}")

    if touched:
        old["updatedAt"] = now_iso()
        old["sample"] = bool((old.get("cofix") or {}).get("sample")) or any(m.get("sample") for m in old.get("mortgages", []))
        save(path, old)
    return changes, ok


def update_home(data_dir: Path, auto_changes: list[dict]) -> None:
    path = data_dir / "home.json"
    old = load(path)
    auto_changes.sort(key=lambda c: c.get("_size", 0), reverse=True)
    for c in auto_changes:
        c.pop("_size", None)
    manual = [c for c in old.get("changes", []) if not c.get("auto")]
    old["changes"] = (auto_changes[:5] + manual)[:8]
    old["updatedAt"] = now_iso()
    save(path, old)


def run_update(data_dir: Path = DATA_DIR, api_key: str | None = None,
               region: str = "경기", cities: list[str] | None = None) -> dict:
    """반환: {"ok": bool, "messages": [str, ...]}"""
    log: list[str] = []
    cities = cities if cities is not None else ["안양시"]
    c1, ok1 = update_rates(data_dir, api_key, region, cities, log)
    c2, ok2 = update_loans(data_dir, api_key, log)
    changes = c1 + c2
    if changes:
        update_home(data_dir, changes)
    log.append(f"변경 {len(changes)}건")
    return {"ok": ok1 and ok2, "messages": log}


def _env_cities() -> list[str]:
    raw = os.environ.get("KFCC_CITIES", "안양시")
    return [c.strip() for c in raw.split(",") if c.strip()]


if __name__ == "__main__":
    result = run_update(DATA_DIR, os.environ.get("FSS_API_KEY"),
                        os.environ.get("KFCC_REGION", "경기"), _env_cities())
    print("\n".join(result["messages"]))
    # 일부 출처 실패는 정상 운영 범위이므로 Action 을 실패로 만들지 않는다.
    sys.exit(0)
