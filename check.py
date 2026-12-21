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

# 監視する公園(公園コード: 名前)。行を消す/# を外すだけで変更できる。多くしすぎないこと
PARKS = {
    "1000": "日比谷公園",
    "1040": "猿江恩賜公園",
    "1050": "亀戸中央公園",
    "1060": "木場公園",
    "1100": "浮間公園",
    "1110": "城北中央公園",
    "1160": "大島小松川公園"
    # "1180": "善福寺川緑地",
    # "1190": "光が丘公園",
    # "1205": "石神井公園",
    # "1220": "井の頭恩賜公園",
    # "1230": "武蔵野中央公園",
    # "1240": "小金井公園",
}
PURPOSE = "1000_1030"  # テニス(人工芝)
DAYS = 28
INTERVAL = 3  # 通信の間隔(秒)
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
        with opener.open(req, timeout=30) as res:
            return res.read().decode("cp932", "replace")

    return request


def is_target(day, hour):
    """########"""
    return True
    if day.weekday() >= 5 or jpholiday.is_holiday(day):
        return True
    return day.weekday() == 4 and hour >= 19


def fetch_park(request, code, today):
    """空いている枠を {キー: 空き面数} で返す。"""
    slots, offset = {}, 0
    for _ in range(5):
        data = json.loads(request("rsvWOpeUnreservedSearchAjaxAction.do", {
            "displayNo": "prwre1000", "daystart": today.isoformat(), "days": DAYS,
            "date": "3", "offset": offset, "limit": 200,
            "selectPpsClPpscd": PURPOSE, "selectAreaBcd": code, "selectIcd": "0",
            "dayofweekClearFlg": "1", "timezoneClearFlg": "1",
        }))
        rows = data["results"]
        for r in rows:
            if str(r["bcd"]) != code:
                raise RuntimeError("別の公園のデータが返りました")
            if str(r.get("mediaFlg")) == "2":  # 予約ボタンが出ない枠
                continue
            day = dt.datetime.strptime(str(r["useYmd"]), "%Y%m%d").date()
            starts = str(r.get("sTimeZones") or r["sTime"]).split("|")
            for s in starts:
                hour = int(s) // 100
                count = int(r.get("fieldCnt") or 0)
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
                     f"{int(hour)}:00〜 {PARKS[code]} {slots[key]}面")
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
    try:
        with open(STATE, encoding="utf-8") as f:
            old = json.load(f)
    except FileNotFoundError:
        old = []

    request = make_session()
    if "rsvWOpeInstSrchVacantAction" not in request(""):
        sys.exit("トップページが想定外です(メンテナンスやアクセス制限の可能性)")

    slots, failed = {}, []
    for code, name in PARKS.items():
        try:
            slots.update(fetch_park(request, code, today))
        except Exception as e:  # 再試行はせず、次の回に任せる
            print(f"{name}: 取得失敗 {e}")
            failed.append(code)
    if len(failed) == len(PARKS):
        sys.exit("すべての公園で取得に失敗しました")

    new = set(slots) - set(old)
    if new:
        notify(message(new, slots))  # 送信に失敗したら状態を保存せず、次回もう一度通知する
    # 取得に失敗した公園は前回の結果を残す(二重通知を防ぐ)
    keep = [k for k in old if k.split("|")[0] in failed]
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(sorted(set(slots) | set(keep)), f, indent=1)
    print(f"対象の空き {len(slots)} 件 / 新規 {len(new)} 件")


if __name__ == "__main__":
    main()
