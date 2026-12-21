"""都立公園テニスコートの空き監視(読み取りのみ・ログインなし)。金曜19時以降と土日祝を通知する。"""
import datetime as dt
import http.cookiejar
import json
import os
import sys
import time
import urllib.parse
import urllib.request

import jpholiday

# 全公園を監視する。通知したくない公園は、先頭の # を外すと除外される。
# (ここにない公園も監視対象。コードと名前は `python check.py --list-parks` で一覧できる)
EXCLUDE = {
    # "1000": "日比谷公園",
    # "1040": "猿江恩賜公園",
    # "1050": "亀戸中央公園",
    # "1060": "木場公園",
    # "1100": "浮間公園",
    # "1110": "城北中央公園",
    # "1160": "大島小松川公園",
    # "1180": "善福寺川緑地",
    # "1190": "光が丘公園",
    # "1205": "石神井公園",
    # "1220": "井の頭恩賜公園",
    # "1230": "武蔵野中央公園",
    # "1240": "小金井公園",
}
NAMES = {}  # 公園コード -> 公園名(取得結果から埋める)
PURPOSE = "1000_1030"  # テニス(人工芝)
DAYS = 28
INTERVAL = 3  # 通信の間隔(秒)
ALL_PARKS = "0"  # selectAreaBcd=0 で全公園を1回の通信で取得
BASE = "https://kouen.sports.metro.tokyo.lg.jp/web/"
STATE = "state.json"
JST = dt.timezone(dt.timedelta(hours=9))


def make_session():
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(path, form=None):
        time.sleep(INTERVAL)
        data = urllib.parse.urlencode(form).encode() if form else None
        req = urllib.request.Request(BASE + path, data=data,
                                     headers={"User-Agent": "Mozilla/5.0 (personal vacancy checker)"})
        with opener.open(req, timeout=90) as res:
            return res.read().decode("cp932", "replace")

    return request


def is_target(day, hour):
    if day.weekday() >= 5 or jpholiday.is_holiday(day):
        return True
    return day.weekday() == 4 and hour >= 19


def fetch_all(request, today):
    """全公園の空き枠を {キー: 空き面数} で返す。公園名は NAMES に入る。"""
    slots, offset = {}, 0
    for _ in range(5):
        data = json.loads(request("rsvWOpeUnreservedSearchAjaxAction.do", {
            "displayNo": "prwre1000", "daystart": today.isoformat(), "days": DAYS,
            "date": "3", "offset": offset, "limit": 1000,
            "selectPpsClPpscd": PURPOSE, "selectAreaBcd": ALL_PARKS, "selectIcd": "0",
            "dayofweekClearFlg": "1", "timezoneClearFlg": "1",
        }))
        rows = data["results"]
        for r in rows:
            code = str(r["bcd"])
            NAMES[code] = r.get("bcdNm") or code
            if code in EXCLUDE or str(r.get("mediaFlg")) == "2":  # 予約ボタンが出ない枠
                continue
            day = dt.datetime.strptime(str(r["useYmd"]), "%Y%m%d").date()
            count = int(r.get("fieldCnt") or 0)
            for s in str(r.get("sTimeZones") or r["sTime"]).split("|"):
                hour = int(s) // 100
                if count > 0 and is_target(day, hour):
                    key = f"{code}|{day.isoformat()}|{hour:02d}"
                    slots[key] = slots.get(key, 0) + count
        nxt = data.get("next")
        if not rows or not isinstance(nxt, int) or nxt > data["all"]:
            break
        offset = nxt
    return slots


def message(keys, slots):
    lines = ["🎾 テニスコートに空きが出ました"]
    for key in sorted(keys, key=lambda k: k.split("|")[1:]):
        code, ymd, hour = key.split("|")
        day = dt.date.fromisoformat(ymd)
        lines.append(f"{day.month}/{day.day}({'月火水木金土日'[day.weekday()]}) "
                     f"{int(hour)}:00〜 {NAMES.get(code, code)} {slots[key]}面")
    return lines


def notify(lines):
    url = os.environ["WEBHOOK_URL"]
    field = "text" if "hooks.slack.com" in url else "content"  # Slack / Discord
    chunks = [""]
    for line in lines:
        if len(chunks[-1]) + len(line) > 1700:
            chunks.append("")
        chunks[-1] += line + "\n"
    chunks[-1] += BASE
    for chunk in chunks:
        req = urllib.request.Request(
            url, data=json.dumps({field: chunk}).encode(),
            headers={"Content-Type": "application/json", "User-Agent": "tennis-notify/1.0"})
        urllib.request.urlopen(req, timeout=30).close()
        time.sleep(1)


def main():
    if "--test" in sys.argv:
        notify(["テスト通知です"])
        return
    today = dt.datetime.now(JST).date()
    old = []
    try:
        with open(STATE, encoding="utf-8") as f:
            old = json.load(f)
    except FileNotFoundError:
        pass

    request = make_session()
    if "rsvWOpeInstSrchVacantAction" not in request(""):
        sys.exit("トップページが想定外です(メンテナンスやアクセス制限の可能性)")
    slots = fetch_all(request, today)  # 失敗したら例外で終了(再試行はしない)
    if "--list-parks" in sys.argv:
        for code, name in sorted(NAMES.items()):
            print(f'    # "{code}": "{name}",')
        return

    new = set(slots) - set(old)
    if new:
        notify(message(new, slots))  # 送信に失敗したら状態を保存せず、次回もう一度通知する
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(sorted(slots), f, indent=1)
    print(f"対象の空き {len(slots)} 件 / 新規 {len(new)} 件 / 公園 {len(NAMES)} 件")


if __name__ == "__main__":
    main()
