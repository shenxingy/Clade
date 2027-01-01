"""Fill an empty board with made-up content, for the browser check.

Everything here is invented: a small shop that sells plants, its questions, answers and lanes. Run it with BOARD_DATA pointing at a scratch folder; it refuses
one that holds a board. `seed.py notes CARD` leaves notes in every state on the service that
BOARD_ORIGIN names, by the ways he and the lanes have, and prints their numbers. CARD is an open question.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from board.config import Config
from board.store import Store

NOW = time.time()
MIN, HOUR, DAY = 60, 3600, 86400
MIDNIGHT = (datetime.now(ZoneInfo("America/Los_Angeles")) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
YES_NO = [{"id": "yes", "label": "同意"}, {"id": "no", "label": "不同意"}, {"id": "later", "label": "先放着"}]


def card(cid: str, number: str, title: str, what: str, if_yes: str, if_nothing: str, recommend: str, **more) -> dict:
    return {"id": cid, "number": number, "title": title, "what": what, "if_yes": if_yes, "if_nothing": if_nothing,
            "recommend": recommend, "recommended": "yes", "options": YES_NO, "lane": "demo", **more}


OPEN = [
    card("demo-post", "1", "示例：满多少钱免运费，从 60 美元改成 40 美元吗？",
         "一家卖盆栽的小网店。现在买满 60 美元免运费，不到的每单收 7 美元，结账那一页会写还差多少。",
         "今天下午改好，先上测试站，下一次上线时生效。每个月大约多花 90 美元运费。",
         "维持 60 美元，什么都不变。", "同意。上个月有 85 个人停在差 20 美元以内的地方，其中只有 6 个人又加了东西。",
         group="今天", due="2026-12-28", sources=[{"label": "TASK-1", "url": "https://example.com/task-1"},
                                                  {"label": "上个月的订单", "url": "https://example.com/orders"}]),
    card("demo-long", "2",
         "示例：旧的植物名称表要不要整个换掉？它有一半的名字已经两年没有人用过，但是有三家供货的苗圃还在按老格式读它，换的时候要分两步走",
         "这张表是开店那年手工抄的，大约 3100 个名字。每次有新的盆栽上架都会先查它。问题是同一种植物会有好几个名字，"
         "所以两年前抄的名字，今天可能指的是另一种植物。上个月有 14 位客人写信来说收到的和网页上写的不一样，我们一个一个手工改掉了。\n"
         "三家苗圃每天早上来取一次整张表，它们的程序认的是旧的列名。",
         "分两步。第一步今天就能做：两年没有人用过的名字不再直接显示，只在搜索时作为参考。第二步在下个月：给三家苗圃发新格式，"
         "旧格式再保留 60 天。两步都能退回去，退回去需要 10 分钟。",
         "继续手工处理来信，每封大约 15 分钟。写错的名字会越来越多，因为表只增不减。",
         "先做第一步，第二步等苗圃回信再定。第一步能解决来信里的 12 件，而且不影响任何一家苗圃。",
         group="今天", recommended="step1", due=MIDNIGHT.isoformat(),
         more=[{"title": "两步各要多久", "text": "第一步半天，其中一小时是在测试站上看结果。\n第二步三天，要等三家苗圃都回信。"}],
         options=[{"id": "step1", "label": "先做第一步"}, {"id": "both", "label": "两步都做"},
                  {"id": "stop", "label": "整张表先停用，等新的做好"}, {"id": "no", "label": "不动"}]),
    card("demo-mail", "39", "示例：每周一早上给你发一封订单小结，要吗？",
         "一页纸：上周有多少单、卖得最好的是什么、哪里出了错。", "从下周一早上 7 点开始发，随时能停。",
         "不发，数字还是放在网页上。", "不用发。网页上已经有，而且是最新的。", group="可以等的", recommended="no"),
]
# Asked by the check itself, one at a time: three choices, and one he does with his own hands.
LATER = {
    "a": card("demo-a", "5", "示例：先做哪一个？", "三个都能做。", "先做它。", "都不做。", "先做第一个。", group="今天"),
    "hand": card("demo-hand", "6", "示例：在手机上把通知打开", "只有你的手机能点。", "通知会来。", "通知不来。", "今天就做，只要一分钟。", group="今天",
                 how="1. 打开设置。\n2. 点通知。", by_hand=True),
}

DECIDED = [  # id, title, choice, words, how it went on, hours ago
    ("d1", "网站首页的第一句话要不要换？", "yes", "可以，但是短一点", None, 0.6),
    ("d2", "测试站只让店里的人打开，可以吗？", "yes", None, ("taken", "正在改网络设置"), 2),
    ("d3", "纸箱换一家便宜的供应商？", "no", "先不要。\n上次换的时候有两天送不到货，我不想再来一次。", ("done", "没有换。原来的供应商续了三个月。"), 5),
    ("d4", "后面那间暖房的灯，下班后关掉？", "yes", None, ("done", "已经关了，每个月少花 35 美元。早上 6 点自己会开。"), 9),
    ("d5", "养护说明要不要出法文？", "later", "明年再说", None, 22),
    ("d6", "苗圃的名字放在首页下面？", "yes", None, ("done", "放好了，三个名字。"), 26),
    ("d7", "去年的商品照片还留着吗？", "no", "删掉", ("taken", None), 30),
    ("d8", "把退货的期限写到结账页？", "yes", None, ("done", "写好了，今天早上上线。"), 47),
    ("d9", "周报里去掉已经不卖的盆栽？", "yes", None, None, 60),
    ("d10", "登录页加一个「记住我」？", "yes", "加", ("done", "加好了。"), 75),
    ("d11", "商品照片的上限从 5 MB 提到 12 MB？", "yes", None, ("done", "改好了，最大 12 MB。"), 98),
    ("d12", "客服信箱换成新的地址？", "no", None, None, 170),
]

SCREEN = """ Bash command

   python3 made_up_names.py --older-than 730 --list /a/very/long/made-up/path/that/has/no/place/to/break/names-of-two-years-ago.csv

 Do you want to proceed?
 ❯ 1. Yes
   2. No"""
LANES = [
    ("pots", "stuck", "给花盆的页面加上尺寸图", "测试站的磁盘满了，等人清出 4 GB。", 3),
    ("names", "asks", "把没人用的植物名称从表里拿掉", "它问两年前的名字算不算没人用。lead 会处理。", 1.5),
    ("bill", "asks", "核对上个月的运费账单", "它的屏幕上有一项要选，lead 会处理。", 0.7),
    *[(f"lane{i}", "working", s, None, 0.4 + i * 0.9) for i, s in enumerate([
        "把登录页的错误提示写清楚", "量一量商品照片要多少秒才出来", "修手机上按钮被键盘挡住的问题", "准备下一次上线的清单",
        "把旧的说明文档合并成一份", "给购物车补 30 个测试", "看昨晚的报错，找出重复的那几个", "把测试站的数据换成假的",
        "让网页在慢网络下也先显示文字", "整理没有人用的分支", "重写浇水提醒的说明", "比较三家快递的价格"])],
    ("site2", "idle", "网站文字的小修改，等下一批", None, 20),
    ("docs2", "idle", "接口文档，等新的例子", None, 30),
    ("night4", "resting", "复核昨天的改动", "额度用完，周四 09:00 恢复。不需要你做什么。", 9),
    ("db9", "finished", "数据库的备份改成每天两次", None, 6),
    ("icons", "finished", "换掉旧的小图标", None, 8),
    ("mail3", "finished", "退信的处理改成自动的", None, 12),
]

def seed(store: Store) -> None:
    for i, c in enumerate(OPEN):
        store.put_card(c, position=i)
    for cid, title, choice, text, after, hours in DECIDED:
        source = "old" if cid in ("d5", "d9", "d12") else "board"
        at = NOW - hours * HOUR
        store.put_card(card(cid, "", f"示例：{title}", "一件做过的事。", "会改。", "不改。", "同意。"), position=500, source=source, at=at)
        label = next(o["label"] for o in YES_NO if o["id"] == choice)
        rows = [{"card": cid, "kind": "answer", "choice": choice, "label": label, "text": text, "actor": "kim", "at": at}]
        if after:
            rows.append({"card": cid, "kind": after[0], "text": after[1], "actor": "demo", "at": at + 0.4 * HOUR})
        if cid == "d4":
            rows.insert(0, {**rows[0], "choice": "no", "label": "不同意", "at": at - HOUR})
            rows.append({"card": cid, "kind": "comment", "text": "周末也关", "actor": "kim", "at": at + HOUR / 2})
        if cid == "d2":
            rows.append({"card": cid, "kind": "comment", "text": "三处设置都打开了。（助手代写，操作也是）", "actor": "kim", "at": at + 60})
            rows.append({"card": cid, "kind": "comment", "text": "这是一段很长的话，" * 30 + "到这里才说完。", "actor": "kim", "at": at + 120})
        store.carry_over([{**r, "source": source, "source_id": f"seed-{cid}-{n}"} for n, r in enumerate(rows)])
    # One that he answered in words only, before the board: such a question is carried over without options.
    at = NOW - 40 * HOUR
    store.put_card({"id": "old-words", "title": "示例：旧页面上只写了话的一条"}, position=500, source="old:demo", at=at)
    store.carry_over([{"card": "old-words", "kind": "answer", "text": "这样可以", "actor": "kim", "at": at, "source": "old:demo",
                       "source_id": "seed-old-words"}])
    lanes = [{"name": n, "session": n, "state": s, "doing": f"示例：{d}", "why": w, "since": NOW - h * HOUR, "status_at": NOW - 300,
              "asks_source": SCREEN if n == "names" else None,
              "doing_source": None if n == "lane3" else f"{n}: made-up English status line, step 2 of 4, next: run the checks"}
             for n, s, d, w, h in LANES]
    counts = {k: sum(x["state"] == k for x in lanes) for k in ("working", "idle", "stuck", "asks", "resting", "finished")}
    store.put_snapshot("lanes", {"counts": counts, "lanes": lanes})
    store.put_snapshot("directions", {"items": [
        {"id": "x1", "title": "示例：给新手做一个三十秒的选植物小问答", "why": "新来的客人不知道自己家里适合养什么，现在只能写信问。", "state": "started",
         "lane": "lane1", "result": "第一版的画面做好了，在找十位客人试。", "at": NOW - DAY},
        {"id": "x2", "title": "示例：各地什么时候该换盆的地图", "why": "我们有两年的记录，没有人把它画出来过。", "state": "choosing", "at": NOW - HOUR},
        *[{"id": f"y{i}", "title": f"示例：第 {i} 个想法", "why": "先量一量再说。", "state": "started", "at": NOW - DAY} for i in range(8)],
        {"id": "x4", "title": "示例：试过的一条", "why": "看看能不能从照片认出叶子的毛病。", "state": "finished", "result": "还不行，40 张里错了 11 张。", "at": NOW - DAY},
        {"id": "x3", "title": "示例：提醒浇水的手机小程序", "why": "人们最常忘的就是浇水。", "state": "dropped",
         "result": "已经有三家做得很好，我们不做。", "at": NOW - 2 * DAY}]})


# ─── Notes: one in every state ───────────────────────────────────

NOTES = {
    "asking": "示例：看看哪家打印店能印这批贴纸",
    "choose": "示例：老客户的价格要不要跟着新的走",
    "done": "示例：查一下上个月快递费为什么多了 38 美元",
    "kept": "示例：记一下，仓库的备用钥匙在 Sam 那里",
    "talked": "示例：周报改短一点\n  只留三件事\n  每件事一句话",
    "doing": "示例：把换盆的说明重写一遍，现在的太长，没有人看得完",
    "read": "示例：想一张放进包裹里的养护卡片",
    "told": "示例：约摄影师拍新的商品照片",
    "long": "示例：" + "这是一条写得很长的备忘，里面什么都有一点，先放在这里，以后慢慢看。" * 16 + "最后一句：记得问 Lee。",
    "new": "示例：试试 https://example.com/a-very-long-address/that-never-seems-to-end/and-still-goes-on/and-on.html 这个工具",
    "closed": "示例：把旧的测试账号关掉",
    "withdrawn": "示例：给网站换一个圣诞节的图标",
    "several": "示例：订机票，还有把护照照片重新拍一张",
    "both": "示例：买咖啡。换灯泡",
}


def notes(cfg: Config, card_id: str) -> dict[str, int]:
    def post(**body) -> dict:
        ask = urllib.request.Request(f"{cfg.origin}/api/note", json.dumps({"request_id": str(uuid.uuid4()), **body}).encode(), {
            "Content-Type": "application/json", "Origin": cfg.origin, "X-Board-Proxy-Proof": cfg.proof(), "X-Board-Login": cfg.owner})
        with urllib.request.urlopen(ask, timeout=20) as reply:
            return json.load(reply)

    def lane(*args: str, text: str | None = None) -> str:
        return subprocess.run([sys.executable, "-m", "board", "note", *args], input=text, text=True, check=True, capture_output=True).stdout

    def last(n: int) -> str:
        return str(json.loads(lane("show", str(n), "--json"))["last"])

    def say(name: str, state: str, *text: str) -> None:
        lane("say", str(ids[name]), "--read", last(ids[name]), "--state", state, "--lane", "demo", *text)

    def he(name: str, do: str, **more) -> None:
        post(do=do, note=ids[name], **({"seen": int(last(ids[name]))} if do != "reply" else {}), **more)

    ids = dict(zip(NOTES, (i["id"] for i in post(do="add", items=list(NOTES.values()))["items"]), strict=True))
    say("asking", "seen", "看到了，先去问三家店的价钱。")
    say("asking", "asking", "问到两家能印：一家 120 美元，三天；一家 80 美元，十天。你急着要吗？")
    say("choose", "asking", "这件事会动到 14 个老客户的账单，所以写成了一个问题，请你在那里选。", "--card", card_id)
    say("done", "doing", "在对账单。")
    say("done", "done", "多出来的是两个加急包裹，3 日寄出的。没有乱扣，下个月不会再有。", "--link", "https://example.com/bill", "--label", "账单")
    say("kept", "kept", "记在「仓库」那一页里了。", "--link", "https://example.com/store-room", "--label", "仓库")
    say("talked", "doing", "先看现在的周报哪些没有人点。")
    he("talked", "reply", text="数字那一段可以整个去掉")
    say("talked", "doing", "去掉了。剩下五段，在并成三段。")
    he("talked", "reply", text="标题也短一点")
    say("talked", "doing", "标题改成一行了。")
    say("talked", "asking", "周报发出去的时间要不要也改？现在是周一早上七点。")
    he("talked", "reply", text="改成九点")
    say("doing", "seen")
    say("doing", "doing", "在写第二版，下午给你看。")
    say("read", "seen")
    say("told", "seen", "先问他一月有没有空。")
    he("told", "reply", text="最好是上午，光线好")
    say("closed", "done", "三个旧账号都关了。")
    he("closed", "ok")
    he("withdrawn", "drop")
    for name, pieces in (("several", ["示例：订机票", "把护照照片重新拍一张"]), ("both", ["示例：买咖啡", "换灯泡"])):
        lane("split", str(ids[name]), "-", "--read", last(ids[name]), "--lane", "demo", text=json.dumps({"items": pieces}))
    return ids


if __name__ == "__main__":
    cfg = Config()
    if sys.argv[1:2] == ["notes"]:
        print(json.dumps(notes(cfg, sys.argv[2])))
        sys.exit()
    if sys.argv[1:]:  # the words of one of the later cards, for `board card add`
        print(json.dumps(LATER[sys.argv[1]], ensure_ascii=False))
        sys.exit()
    if cfg.db_path.exists():
        sys.exit("seed: BOARD_DATA must be a new scratch folder")
    seed(Store(cfg.db_path))
    print("seeded", cfg.db_path)
