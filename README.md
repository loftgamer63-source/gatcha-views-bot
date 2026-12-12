# GatchaViewsBot

A Telegram bot that times and logs a **manual** video playback test. It does not open TikTok, automate viewing, generate views, or verify TikTok watch-time analytics.

## Render deployment
1. Create a Render Web Service from this repository.
2. Build command: `pip install -r requirements.txt`
3. Start command: `gunicorn main:app --bind 0.0.0.0:$PORT`
4. Add environment variables:
   - `TELEGRAM_BOT_TOKEN`: your BotFather token (keep private)
   - `WEBHOOK_SECRET`: a long random secret path segment
5. After deployment, copy the service URL and set the `RENDER_EXTERNAL_URL` environment variable to that URL, then redeploy.
6. The app registers its Telegram webhook on startup.

## Commands
- `/start`
- `/test https://www.tiktok.com/@user/video/...`
- `/history`
- `/stats`
- `/stop`
- `/help`

The timer is only an elapsed-time log. It is not proof of a TikTok view.
