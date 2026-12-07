# -*- coding: utf-8 -*-
"""Сторож группы «игра🃏 и отзывы»: печатает новые сообщения, по строке на штуку.

   Читаем журнал воркера, а не Telegram напрямую: у игрового бота стоит
   вебхук, и свой getUpdates сбил бы его — журнал перестал бы наполняться
   совсем.

   Ходим редко и берём мало. Один запрос к журналу — это обращение к списку
   плюс по одному чтению на сообщение, а у хранилища Cloudflare на
   бесплатном плане сто тысяч чтений в сутки. Раз в двадцать пять секунд по
   тридцать сообщений — это сто семь тысяч, и к середине дня журнал начинает
   отвечать пятисоткой. Раз в две минуты по восемь — шесть тысяч.

   Живёт здесь, а не во временной папке сессии: трижды пропадал вместе с ней,
   и каждый раз ответы Даны неделями читал никто.
"""
import io, json, os, subprocess, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SEEN = os.path.join(HERE, ".feed-seen.json")      # не в репозитории, см. .gitignore
KEY  = io.open(os.path.join(ROOT, "feedback-worker", ".read-key"),
               encoding="utf-8").read().strip()
URL  = "https://naidi-feedback.wolfson-u.workers.dev/messages?limit=8"
NL   = chr(10)

def load_seen():
    try: return set(json.load(io.open(SEEN, encoding="utf-8")))
    except Exception: return set()

def save_seen(s):
    try: json.dump(sorted(s)[-400:], io.open(SEEN, "w", encoding="utf-8"))
    except Exception: pass

def fetch():
    """Ответ журнала или человеческая причина, почему его нет.

       Код ответа берём отдельной строкой: без него и отказ сервера, и мусор
       в теле выглядели одинаково — «журнал не разобрался», — и пятисотку
       воркера пришлось бы искать руками.
    """
    r = subprocess.run(["curl", "-s", "--max-time", "25", "-w", NL + "%{http_code}",
                        "-H", "Authorization: Bearer " + KEY, URL],
                       capture_output=True)
    if r.returncode != 0:
        return None, "curl вернул %d" % r.returncode
    body, _, code = r.stdout.decode("utf-8", "replace").rpartition(NL)
    if code != "200":
        return None, "воркер ответил %s: %s" % (code, body.strip()[:120] or "пусто")
    try:
        return json.loads(body), None
    except Exception:
        return None, "журнал не разобрался"

seen = load_seen()
first = not os.path.exists(SEEN)      # при самом первом запуске молчим: это не новости
last_fail = 0.0

while True:
    rows, err = fetch()
    if err:
        now = time.time()
        if now - last_fail > 3600:    # о поломке хватит раза в час
            last_fail = now
            print("СТОРОЖ НЕ ДОСТУЧАЛСЯ ДО ЖУРНАЛА: " + err, flush=True)
        time.sleep(120); continue

    fresh = []
    for row in reversed(rows):        # в журнале новые сверху
        rid = "%s:%s" % (row.get("id"), row.get("date"))
        if rid in seen: continue
        seen.add(rid)
        who, kind = row.get("from") or "?", row.get("kind") or ""
        if who.startswith("Yury") or who == "бот" or kind == "say": continue
        text = (row.get("text") or "").replace(NL, " / ")
        fresh.append("%s%s: %s" % (who, " [отзыв]" if kind == "feedback" else "", text[:600]))

    save_seen(seen)
    if fresh and not first:
        for line in fresh: print(line, flush=True)
    first = False
    time.sleep(120)
