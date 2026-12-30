"""ดึงราคาหุ้นรายวันจาก Yahoo Finance แล้วเก็บเป็น JSON ในโฟลเดอร์ out"""
import csv, datetime as dt, io, json, os, re, sys, time, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
import yfinance as yf

# ตลาด: ส่วนต่อท้ายใน Yahoo, เขตเวลา, เวลาที่ถือว่าแท่งวันนี้ปิดแล้ว
MARKET = {"th": (".BK", "Asia/Bangkok", dt.time(17, 10)), "us": ("", "America/New_York", dt.time(16, 30))}
OUT = Path("out")
SP500 = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"


def read_list():
    seen = {}
    for line in Path("stocks.txt").read_text(encoding="utf-8-sig").splitlines():
        p = line.split("#")[0].split(None, 2)
        if len(p) >= 2 and p[0].lower() in MARKET and re.fullmatch(r"[A-Za-z0-9.&-]{1,15}", p[1]):
            m, s = p[0].lower(), p[1].upper()
            seen[m, s] = p[2].strip() if len(p) > 2 else ""
    return seen


def add_new_sp500(want):
    """เติมหุ้นที่เพิ่งเข้า S&P 500 ให้เอง ถ้าโหลดรายชื่อไม่ได้ก็ใช้ stocks.txt อย่างเดียว"""
    try:
        text = urllib.request.urlopen(SP500, timeout=30).read().decode("utf-8")
        rows = {r["Symbol"].strip().replace(".", "-"): r["Security"].strip() for r in csv.DictReader(io.StringIO(text))}
        if not 490 <= len(rows) <= 515 or not all(re.fullmatch(r"[A-Z-]{1,6}", s) for s in rows):
            raise ValueError("รายชื่อผิดปกติ")
        for s, name in rows.items():
            want.setdefault(("us", s), name)
    except Exception as e:
        print("::warning::โหลดรายชื่อ S&P 500 ไม่ได้", e)


THAI = "https://raw.githubusercontent.com/lumduan/thai-securities-data/main/thai_securities_market_{}_th.json"


def thai_name(n):
    n = re.sub(r"\s+", " ", n).strip()
    # กองอสังหาฯ ทรัสต์ และกองโครงสร้างพื้นฐาน แยกจากกองทุน ETF
    if n.startswith("กอง"):
        return "ทรัสต์/กองอสังหาฯ " + n
    return re.sub(r"\s*(จำกัด)?\s*\(\s*มหาชน\s*\)$", "", re.sub(r"^บริษัท\s*", "", n)).strip()


def add_new_thai(want):
    """เติมหุ้นที่เพิ่งเข้าตลาด SET และ mai ให้เอง"""
    try:
        rows = []
        for m in ("set", "mai"):
            rows += json.loads(urllib.request.urlopen(THAI.format(m), timeout=30).read().decode("utf-8"))
        ok = [r for r in rows if re.fullmatch(r"[A-Za-z0-9.&-]{1,15}", r["symbol"])]
        if not 700 <= len(ok) <= 1300:
            raise ValueError("รายชื่อผิดปกติ")
        for r in ok:
            want.setdefault(("th", r["symbol"].upper()), thai_name(r["name"]))
    except Exception as e:
        print("::warning::โหลดรายชื่อหุ้นไทยไม่ได้", e)


def bars(df, market):
    _, tz, close = MARKET[market]
    now = dt.datetime.now(ZoneInfo(tz))
    rows = []
    for t, r in df.dropna(subset=["Open", "High", "Low", "Close"]).iterrows():
        if not r["Volume"] > 0 or r["Low"] <= 0:
            continue
        if t.date() > now.date() or (t.date() == now.date() and now.time() < close):
            continue  # แท่งวันนี้ยังไม่ปิด
        rows.append([t.strftime("%Y-%m-%d")] + [round(float(r[c]), 2 if r["Close"] >= 5 else 4) for c in ("Open", "High", "Low", "Close")])
    return rows


def keep_newer(path, rows):
    """บางครั้ง Yahoo ส่งวันล่าสุดมาไม่ครบ ให้เก็บแท่งที่ใหม่กว่าซึ่งเคยได้มาแล้วไว้ (ยกเว้นราคาถูกปรับ เช่น แตกพาร์)"""
    try:
        old = json.loads(path.read_text())
    except (OSError, ValueError):
        return rows
    last = rows[-1][0]
    same = next((r for r in reversed(old) if r[0] == last), None)
    if same and abs(same[4] / rows[-1][4] - 1) < 0.01:
        return rows + [r for r in old if r[0] > last]
    return rows


def fetch(tickers):
    # ไม่ปรับปันผล เพื่อให้ราคาตรงกับกราฟทั่วไป (การแตกพาร์ปรับให้แล้ว)
    return yf.download(tickers, period="10y", interval="1d", auto_adjust=False, group_by="ticker", progress=False)


def main():
    if os.environ.get("CRON", "").startswith("23 0"):
        return  # รอบนี้สแกนคริปโตอย่างเดียว
    want = read_list()
    add_new_sp500(want)
    add_new_thai(want)
    # รอบเย็นดึงเฉพาะหุ้นไทย รอบเช้าดึงเฉพาะหุ้นสหรัฐ กดรันเองดึงทั้งคู่
    cron = os.environ.get("CRON", "")
    todo = ["th"] if cron.startswith("17 11") else ["us"] if cron.startswith("37 22") else ["th", "us"]
    try:
        old = json.loads((OUT / "meta.json").read_text(encoding="utf-8"))
        up = old.get("up") or {m: old["updated"] for m in MARKET}
    except (OSError, ValueError, KeyError):
        old, up = {}, {}
    good = 0
    tv = {(x["m"], x["s"]): x.get("tv") for x in old.get("list", [])}
    for m in todo:
        suffix, all_ = MARKET[m][0], [s for k, s in want if k == m]
        left, done = all_, set()
        (OUT / m).mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            if not left:
                break
            if attempt:
                time.sleep(60)
            for i in range(0, len(left), 25):
                part = left[i:i + 25]
                try:
                    data = fetch([s + suffix for s in part])
                except Exception as e:
                    print("ดึงไม่สำเร็จ", e)
                    continue
                for s in part:
                    try:
                        rows = bars(data[s + suffix], m)
                    except KeyError:
                        rows = []
                    if rows:
                        rows = keep_newer(OUT / m / f"{s}.json", rows)
                        (OUT / m / f"{s}.json").write_text(json.dumps(rows, separators=(",", ":")))
                        done.add(s)
                        # มูลค่าซื้อขายเฉลี่ยต่อวัน 20 วันทำการล่าสุด นับวันที่ไม่มีการซื้อขายเป็นศูนย์
                        d = data[s + suffix].tail(20)
                        tv[m, s] = int((d["Close"] * d["Volume"]).fillna(0).sum() / 20)
                time.sleep(2)
            left = [s for s in left if s not in done]
        print(f"{m}: ได้ {len(done)}/{len(all_)} ตัว")
        if left:
            print("::warning::ไม่ได้ข้อมูล", m, " ".join(left))
        if len(done) >= len(all_) / 2:
            up[m] = int(time.time() * 1000)
            good += 1
    if not good:
        sys.exit("ได้ข้อมูลไม่ถึงครึ่ง ใช้ข้อมูลเดิมต่อ")
    items = [{"m": m, "s": s, "n": n, "tv": tv.get((m, s)), "has": (OUT / m / f"{s}.json").exists()} for (m, s), n in want.items()]
    for m in MARKET:
        for f in (OUT / m).glob("*.json"):
            if (m, f.stem) not in want:
                f.unlink()
    try:
        fx = round(float(yf.download("THB=X", period="5d", progress=False, multi_level_index=False)["Close"].dropna().iloc[-1]), 4)
    except Exception as e:
        print("::warning::ดึงค่าเงินไม่ได้", e)
        fx = old.get("fx")
    meta = {"fx": fx, "updated": int(time.time() * 1000), "up": up, "list": items}
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
