import os, re, time, random, sqlite3, threading, requests
from flask import Flask, request, jsonify

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "change-this-secret")
PUBLIC_URL = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
DB = os.environ.get("DATABASE_PATH", "/tmp/gatcha.db")
API = f"https://api.telegram.org/bot{TOKEN}"
app = Flask(__name__)

def db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS tests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER, url TEXT, started REAL, duration INTEGER, finished REAL
    )""")
    con.commit()
    return con

def send(chat_id, text, keyboard=None):
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if keyboard:
        payload["reply_markup"] = {"keyboard": keyboard, "resize_keyboard": True}
    requests.post(f"{API}/sendMessage", json=payload, timeout=15)

def finish_test(chat_id, test_id, duration):
    con = db()
    row = con.execute("SELECT url, started FROM tests WHERE id=? AND chat_id=?",
                      (test_id, chat_id)).fetchone()
    if row and row[1] is not None:
        con.execute("UPDATE tests SET finished=? WHERE id=?", (time.time(), test_id))
        con.commit()
        send(chat_id, f"⏱ Test timer finished ({duration} seconds).\n"
                      f"This records elapsed test time only. It does NOT open or watch TikTok "
                      f"or create a TikTok view.\nVideo: {row[0]}")
    con.close()

def handle_message(message):
    chat_id = message["chat"]["id"]
    text = (message.get("text") or "").strip()

    if text.startswith("/start"):
        send(chat_id,
             "👋 Welcome to GatchaViewsBot!\n\n"
             "I can time and log a manual playback test. I do not automate TikTok viewing "
             "or generate views.\n\n"
             "Send /test followed by a TikTok URL to start a 40–60 second timer.\n"
             "/history — recent test records\n/stats — your totals\n/help — commands")
    elif text.startswith("/help"):
        send(chat_id, "/test <TikTok URL> — start a 40–60 second timer\n"
                      "/history — recent records\n/stats — totals\n"
                      "/stop — stop the current timer\n\n"
                      "The timer measures elapsed time only; it does not play the video.")
    elif text.startswith("/test"):
        match = re.search(r"https?://\S+", text)
        if not match or not ("tiktok.com/" in match.group(0).lower()):
            send(chat_id, "Please send: /test https://www.tiktok.com/@user/video/...")
            return
        duration = random.randint(40, 60)
        con = db()
        cur = con.execute("INSERT INTO tests(chat_id,url,started,duration) VALUES(?,?,?,?)",
                          (chat_id, match.group(0), time.time(), duration))
        test_id = cur.lastrowid
        con.commit()
        con.close()
        timer = threading.Timer(duration, finish_test, args=(chat_id, test_id, duration))
        timer.daemon = True
        timer.start()
        send(chat_id, f"▶️ Manual playback-test timer started.\n"
                      f"Target duration: {duration} seconds.\n"
                      f"Open the video yourself in TikTok if you want to test playback.\n"
                      f"I only measure the timer; I cannot verify TikTok watch time or views.\n"
                      f"Test ID: {test_id}\nUse /stop to stop the timer.")
    elif text.startswith("/stop"):
        con = db()
        row = con.execute("SELECT id, started FROM tests WHERE chat_id=? AND finished IS NULL "
                          "ORDER BY id DESC LIMIT 1", (chat_id,)).fetchone()
        if not row:
            send(chat_id, "You don't have an active timer.")
        else:
            elapsed = max(0, int(time.time() - row[1]))
            con.execute("UPDATE tests SET finished=? WHERE id=?", (time.time(), row[0]))
            con.commit()
            send(chat_id, f"Timer stopped. Elapsed: {elapsed} seconds. "
                          "This is not verified TikTok watch time.")
        con.close()
    elif text.startswith("/history"):
        con = db()
        rows = con.execute("SELECT id,url,started,duration,finished FROM tests "
                           "WHERE chat_id=? ORDER BY id DESC LIMIT 10", (chat_id,)).fetchall()
        con.close()
        if not rows:
            send(chat_id, "No test records yet.")
        else:
            lines = ["Recent timer records:"]
            for rid, url, started, duration, finished in rows:
                state = "finished" if finished else "timer pending"
                lines.append(f"#{rid} · target {duration}s · {state}\n{url}")
            send(chat_id, "\n\n".join(lines))
    elif text.startswith("/stats"):
        con = db()
        total, count = con.execute("SELECT COALESCE(SUM(CASE WHEN finished IS NOT NULL "
                                   "THEN MIN(duration, CAST(finished-started AS INTEGER)) "
                                   "ELSE 0 END),0), COUNT(*) FROM tests WHERE chat_id=?",
                                   (chat_id,)).fetchone()
        con.close()
        send(chat_id, f"Your records: {count}\nCompleted timer seconds: {total}\n"
                      "These are bot timer measurements, not TikTok analytics.")
    else:
        send(chat_id, "Use /help to see available commands.")

@app.get("/")
def health():
    return jsonify(status="ok", bot="GatchaViewsBot")

@app.post("/telegram/" + WEBHOOK_SECRET)
def webhook():
    update = request.get_json(silent=True) or {}
    message = update.get("message")
    if message:
        try:
            handle_message(message)
        except Exception as exc:
            app.logger.exception("Update handling failed: %s", exc)
    return jsonify(ok=True)

if __name__ == "__main__":
    if PUBLIC_URL:
        requests.post(f"{API}/setWebhook",
                      json={"url": f"{PUBLIC_URL}/telegram/{WEBHOOK_SECRET}"},
                      timeout=20).raise_for_status()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
