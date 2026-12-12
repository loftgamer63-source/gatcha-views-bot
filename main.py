import os, re, time, sqlite3, requests
from urllib.parse import urlparse
from flask import Flask, request, jsonify

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
SECRET = os.environ["WEBHOOK_SECRET"]
PUBLIC_URL = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
DB = os.environ.get("DATABASE_PATH", "/tmp/gatcha.db")
API = f"https://api.telegram.org/bot{TOKEN}"

app = Flask(__name__)

MENU = [
    [{"text": "📤 Submit Video"}, {"text": "🎬 Discover Videos"}],
    [{"text": "📁 My Submissions"}, {"text": "❓ Help"}]
]

def db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER,
        username TEXT,
        url TEXT,
        created REAL,
        active INTEGER DEFAULT 1
    )""")
    con.commit()
    return con

def send(chat_id, message, keyboard=None, inline=None):
    data = {"chat_id": chat_id, "text": message}
    if keyboard:
        data["reply_markup"] = {
            "keyboard": keyboard,
            "resize_keyboard": True
        }
    if inline:
        data["reply_markup"] = {"inline_keyboard": inline}
    requests.post(API + "/sendMessage", json=data, timeout=15).raise_for_status()

def get_url(text):
    match = re.search(r"https?://\S+", text)
    if not match:
        return None
    url = match.group(0).rstrip(".,)")
    host = (urlparse(url).hostname or "").lower()
    if host == "tiktok.com" or host.endswith(".tiktok.com"):
        return url
    return None

def handle(message):
    chat = message["chat"]["id"]
    text = (message.get("text") or "").strip()
    username = message.get("from", {}).get("username", "")

    if text.startswith("/start"):
        send(chat,
             "👋 Welcome to GatchaViewsBot!\n\n"
             "Share your TikTok videos and discover videos from other creators.\n\n"
             "People choose voluntarily which videos to open and watch. "
             "Views and engagement are not guaranteed or verified.",
             MENU)

    elif text == "📤 Submit Video" or text.startswith("/submit"):
        url = get_url(text)
        if not url:
            send(chat,
                 "📤 Send your TikTok link like this:\n"
                 "/submit https://www.tiktok.com/@user/video/123456",
                 MENU)
            return

        con = db()
        count = con.execute(
            "SELECT COUNT(*) FROM submissions WHERE chat_id=? AND active=1",
            (chat,)
        ).fetchone()[0]

        if count >= 3:
            con.close()
            send(chat, "You can have up to 3 active submissions. Remove one before adding another.", MENU)
            return

        cur = con.execute(
            "INSERT INTO submissions(chat_id,username,url,created) VALUES(?,?,?,?)",
            (chat, username, url, time.time())
        )
        number = cur.lastrowid
        con.commit()
        con.close()

        send(chat,
             f"✅ Video submitted successfully!\nSubmission ID: {number}\n"
             "Other users can now discover your link.",
             MENU)

    elif text == "🎬 Discover Videos" or text.startswith("/feed"):
        con = db()
        videos = con.execute(
            "SELECT id,username,url FROM submissions "
            "WHERE active=1 AND chat_id<>? ORDER BY created DESC LIMIT 10",
            (chat,)
        ).fetchall()
        con.close()

        if not videos:
            send(chat, "No other videos have been submitted yet. Invite more creators!", MENU)
            return

        buttons = []
        for number, user, url in videos:
            label = f"▶️ Video #{number}"
            if user:
                label += f" @{user}"
            buttons.append([{"text": label, "url": url}])

        send(chat,
             "🎬 Discover community videos!\n\n"
             "Tap a button to open a video on TikTok. Watching is voluntary.",
             inline=buttons)

    elif text == "📁 My Submissions" or text.startswith("/myvideos"):
        con = db()
        videos = con.execute(
            "SELECT id,url FROM submissions WHERE chat_id=? AND active=1",
            (chat,)
        ).fetchall()
        con.close()

        if not videos:
            send(chat, "You haven't submitted any videos yet.", MENU)
            return

        lines = ["📁 Your videos:"]
        for number, url in videos:
            lines.append(f"#{number}: {url}\nRemove: /remove {number}")
        send(chat, "\n\n".join(lines), MENU)

    elif text.startswith("/remove"):
        parts = text.split()
        if len(parts) != 2 or not parts[1].isdigit():
            send(chat, "Use /remove followed by your submission ID.", MENU)
            return

        con = db()
        cur = con.execute(
            "UPDATE submissions SET active=0 WHERE id=? AND chat_id=? AND active=1",
            (int(parts[1]), chat)
        )
        con.commit()
        con.close()
        send(chat, "✅ Video removed." if cur.rowcount else "Video not found.", MENU)

    elif text == "❓ Help" or text.startswith("/help"):
        send(chat,
             "📤 Submit: /submit followed by your TikTok link\n"
             "🎬 Discover: /feed\n"
             "📁 Your videos: /myvideos\n"
             "🗑 Remove: /remove ID\n\n"
             "This platform helps creators discover shared videos. "
             "It does not generate or guarantee views.",
             MENU)

    else:
        send(chat, "Choose an option from the menu or send /help.", MENU)

@app.get("/")
def home():
    return jsonify(status="ok", bot="GatchaViewsBot")

@app.post("/telegram/" + SECRET)
def webhook():
    update = request.get_json(silent=True) or {}
    if update.get("message"):
        try:
            handle(update["message"])
        except Exception:
            app.logger.exception("Message processing failed")
    return jsonify(ok=True)

if __name__ == "__main__":
    if PUBLIC_URL:
        requests.post(
            API + "/setWebhook",
            json={"url": PUBLIC_URL + "/telegram/" + SECRET},
            timeout=20
        ).raise_for_status()

    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
