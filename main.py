import os
import asyncio
import discord
from discord.ext import commands
from aiohttp import web

# 環境変数から取得（Renderの設定画面で指定）
TOKEN = os.environ.get("DISCORD_TOKEN", "")
PORT = int(os.environ.get("PORT", "10000"))

# あなたがコピーしたチャンネルIDを反映
CHANNEL_A_ID = 1460896758967042210
CHANNEL_B_ID = 1460975042283307018

EDIT_DEBOUNCE_SECONDS = 30

intents = discord.Intents.default()
intents.guilds = True
intents.messages = True
intents.message_content = True # 特権インテント：Developer Portalで要ON

bot = commands.Bot(command_prefix="!", intents=intents)

def peer_channel_id(channel_id: int):
    if channel_id == CHANNEL_A_ID:
        return CHANNEL_B_ID
    if channel_id == CHANNEL_B_ID:
        return CHANNEL_A_ID
    return None

def is_relay_channel(channel_id: int) -> bool:
    return channel_id in (CHANNEL_A_ID, CHANNEL_B_ID)

async def get_text_channel(channel_id: int) -> discord.TextChannel | None:
    try:
        ch = bot.get_channel(channel_id) or await bot.fetch_channel(channel_id)
    except discord.HTTPException:
        return None
    return ch if isinstance(ch, discord.TextChannel) else None

# ===== 編集デバウンス用（メモリ保存） =====
_edit_latest: dict[tuple[int, int], dict] = {}
_edit_task: dict[tuple[int, int], asyncio.Task] = {}

async def _flush_edit(key: tuple[int, int]):
    try:
        await asyncio.sleep(EDIT_DEBOUNCE_SECONDS)
    except asyncio.CancelledError:
        return

    data = _edit_latest.pop(key, None)
    _edit_task.pop(key, None)
    if not data:
        return

    peer_id = data["peer_id"]
    peer_ch = await get_text_channel(peer_id)
    if not peer_ch:
        return

    after_text = (data.get("content") or "").strip()
    if not after_text:
        return

    header = f"[EDIT] {data['author']} edited in {data['guild']}#{data['channel']}"
    body = f"{after_text}\n\nSource: {data['jump_url']}"
    await peer_ch.send(f"{header}\n{body}")

# ==============================================

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (id={bot.user.id})")

@bot.event
async def on_message(message: discord.Message):
    # 自分以外の全ユーザー・Botを通す（無限ループ防止のため自分だけ除外）
    if message.author.id == bot.user.id:
        return
    
    if not message.guild or not isinstance(message.channel, discord.TextChannel):
        return
    if not is_relay_channel(message.channel.id):
        return

    peer_id = peer_channel_id(message.channel.id)
    if peer_id is None:
        return

    peer_ch = await get_text_channel(peer_id)
    if not peer_ch:
        return

    content = (message.content or "").strip()
    if not content:
        # メッセージ本文がない場合は、ファイル添付などの可能性もありますが
        # ここではテキストのみを対象としています
        return

    header = f"[{message.guild.name}#{message.channel.name}] {message.author.display_name}:"
    await peer_ch.send(f"{header}\n{content}")

@bot.event
async def on_message_edit(before: discord.Message, after: discord.Message):
    if after.author.id == bot.user.id:
        return
        
    if not after.guild or not isinstance(after.channel, discord.TextChannel):
        return
    if not is_relay_channel(after.channel.id):
        return

    before_text = (before.content or "").strip()
    after_text = (after.content or "").strip()
    if before_text == after_text:
        return

    peer_id = peer_channel_id(after.channel.id)
    if peer_id is None:
        return

    key = (after.channel.id, after.id)
    _edit_latest[key] = {
        "peer_id": peer_id,
        "content": after.content or "",
        "jump_url": after.jump_url,
        "author": after.author.display_name,
        "guild": after.guild.name,
        "channel": after.channel.name,
    }

    t = _edit_task.get(key)
    if t and not t.done():
        t.cancel()

    _edit_task[key] = asyncio.create_task(_flush_edit(key))

# Renderのスリープ防止用Webサーバー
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
    if not TOKEN:
        # ローカル実行時にトークンがない場合のエラーメッセージ
        print("Error: DISCORD_TOKEN is not set.")
    else:
        asyncio.run(main())
