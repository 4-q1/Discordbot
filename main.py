import os
import asyncio
import discord
from discord.ext import commands
from aiohttp import web, ClientSession

TOKEN = os.environ.get("DISCORD_TOKEN", "")
PORT = int(os.environ.get("PORT", "10000"))
WEBHOOK_URL_A = os.environ.get("WEBHOOK_URL_A", "") # サーバーA用のWebhook

CHANNEL_A_ID = 1460896758967042210
CHANNEL_B_ID = 1460975042283307018

intents = discord.Intents.default()
intents.messages = True
intents.message_content = True
intents.guilds = True

bot = commands.Bot(command_prefix="!", intents=intents)

async def send_via_webhook(content, author):
    """Webhookを使用して、名前とアイコンをコピーして投稿する"""
    async with ClientSession() as session:
        webhook = discord.Webhook.from_url(WEBHOOK_URL_A, session=session)
        await webhook.send(
            content=content,
            username=author.display_name,
            avatar_url=author.display_avatar.url
        )

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")

@bot.event
async def on_message(message: discord.Message):
    if message.author.id == bot.user.id:
        return
    if not message.guild or message.channel.id not in (CHANNEL_A_ID, CHANNEL_B_ID):
        return

    content = (message.content or "").strip()
    if not content:
        return

    # サーバーBからサーバーAへ送る場合 (Webhookで人間っぽく送る)
    if message.channel.id == CHANNEL_B_ID:
        if WEBHOOK_URL_A:
            await send_via_webhook(content, message.author)
        else:
            print("Webhook URL for A is not set.")

    # サーバーAからサーバーBへ送る場合 (これまで通りのBot送信)
    elif message.channel.id == CHANNEL_A_ID:
        target_ch = bot.get_channel(CHANNEL_B_ID) or await bot.fetch_channel(CHANNEL_B_ID)
        if target_ch:
            header = f"[{message.guild.name}#{message.channel.name}] {message.author.display_name}:"
            await target_ch.send(f"{header}\n{content}")

# Webサーバー(UptimeRobot用)
async def health(request):
    return web.Response(text="ok")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()

async def main():
    await start_web_server()
    await bot.start(TOKEN)

if __name__ == "__main__":
    asyncio.run(main())
