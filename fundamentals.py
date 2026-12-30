"""ดึงข้อมูลพื้นฐานหุ้นจาก Yahoo Finance เก็บใน out/fund.json (แต่ละตัวอัปเดตราวเดือนละครั้ง)"""
import json, math, sys, time
from pathlib import Path
import yfinance as yf

F = Path("out/fund.json")
AGE, BUDGET, VER = 30 * 86400, 40 * 60, 2


def num(v):
    return round(float(v), 4) if isinstance(v, (int, float)) and math.isfinite(v) else None


def one(ticker):
    t = yf.Ticker(ticker)
    i = t.get_info() or {}
    if not i.get("quoteType"):
        raise ValueError("ไม่มีข้อมูล")
    price, pe = num(i.get("currentPrice")), num(i.get("trailingPE"))
    same = i.get("financialCurrency") == i.get("currency")  # งบคนละสกุลเงินกับราคา เช่น TSM
    r = {"v": VER, "t": int(time.time()), "q": i["quoteType"], "sec": i.get("sector"), "roe": num(i.get("returnOnEquity")), "de": num(i.get("debtToEquity")), "pe": pe, "ni": [],
         "eps": round(price / pe, 4) if price and pe and pe > 0 else None, "bv": num(i.get("bookValue")) if same else None,
         "dr": num(i.get("dividendRate")), "sh": num(i.get("impliedSharesOutstanding") or i.get("sharesOutstanding")) if same else None}
    if i["quoteType"] == "EQUITY":
        s = t.income_stmt
        if s is not None and "Net Income" in s.index:
            row = s.loc["Net Income"].dropna().sort_index()
            r["ni"] = [[c.strftime("%Y-%m"), float(v)] for c, v in row.items()][-4:]
    return r


def main():
    meta = json.loads(Path("out/meta.json").read_text(encoding="utf-8"))
    try:
        db = json.loads(F.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        db = {}
    want = {f"{x['m']}:{x['s']}": x["s"] + (".BK" if x["m"] == "th" else "") for x in meta["list"] if x["has"]}
    db = {k: v for k, v in db.items() if k in want}
    todo = sorted((k for k in want if db.get(k, {}).get("v") != VER or time.time() - db[k]["t"] > AGE), key=lambda k: db.get(k, {}).get("t", 0))
    start, limited, done = time.time(), 0, 0
    for k in todo:
        if time.time() - start > BUDGET:
            break
        for attempt in range(3):
            try:
                db[k] = one(want[k])
                done += 1
                break
            except Exception as e:
                if "RateLimit" in type(e).__name__ or "Too Many" in str(e):
                    limited += 1
                    time.sleep(60 * (attempt + 1))
                else:
                    print("ข้าม", k, e)
                    break
        if limited >= 5:
            print("::warning::Yahoo จำกัดการดึง จะทำต่อรอบหน้า")
            break
        time.sleep(0.4)
    F.write_text(json.dumps(db, separators=(",", ":")), encoding="utf-8")
    print(f"พื้นฐาน: ดึงใหม่ {done} มีแล้ว {len(db)}/{len(want)}")


if __name__ == "__main__":
    main()
