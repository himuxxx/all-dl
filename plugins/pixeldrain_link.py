# /pd <link> ba /dl <link> dile web tool diye download+upload kore
# Pixeldrain direct link pathay, majhe progress bar edit kore dekhay.
# Env: WEB_TOOL_URL (default niche deya), chaile Railway Variables-e bodlano jabe.
import os, asyncio, aiohttp
from pyrogram import Client, filters
from pyrogram.types import Message

WEB_TOOL_URL = os.environ.get("WEB_TOOL_URL", "https://all-dl-production.up.railway.app").rstrip("/")

def _bar(pct):
    filled = int(pct / 5)
    return "█" * filled + "░" * (20 - filled)

@Client.on_message(filters.command(["pd", "dl"]) & filters.private)
async def pixeldrain_link(client: Client, message: Message):
    parts = message.text.split(maxsplit=2)
    if len(parts) < 2 or not parts[1].startswith("http"):
        await message.reply_text(
            "Link dao vai:\n`/pd https://example.com/video-page`\n"
            "Chaile name-o: `/pd <link> My Video.mp4`")
        return
    url = parts[1]
    name = parts[2] if len(parts) > 2 else None
    msg = await message.reply_text("⏳ Job shuru hocche...")
    try:
        async with aiohttp.ClientSession() as sess:
            async with sess.post(f"{WEB_TOOL_URL}/api/job",
                                 json={"url": url, "name": name}) as r:
                job = await r.json()
            job_id = job.get("id")
            if not job_id:
                await msg.edit_text(f"❌ Job shuru hoyni: {job}")
                return
            last_text = ""
            while True:
                await asyncio.sleep(3)
                async with sess.get(f"{WEB_TOOL_URL}/api/job/{job_id}") as r:
                    s = await r.json()
                status = s.get("status")
                if status == "done":
                    await msg.edit_text(
                        f"✅ **{s.get('name','video')}** ({s.get('total_mb',0)} MB) ready\n\n"
                        f"`{s.get('direct_url')}`")
                    return
                if status == "error":
                    await msg.edit_text(f"❌ Error: {s.get('message','unknown')}")
                    return
                pct = s.get("percent") or 0
                label = "⬇️ Downloading" if status == "downloading" else "⬆️ Uploading"
                text = (f"{label}\n**{s.get('name') or 'Processing...'}**\n"
                        f"{_bar(pct)} {pct}%\n"
                        f"{s.get('done_mb',0)} MB / {s.get('total_mb',0)} MB • {s.get('speed_mb',0)} MB/s")
                if text != last_text:
                    try:
                        await msg.edit_text(text)
                    except Exception:
                        pass
                    last_text = text
    except Exception as e:
        await msg.edit_text(f"❌ Error: {e}")
