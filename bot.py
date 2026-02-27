import os
import re
import json
from datetime import datetime, timezone

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv
import aiohttp

MAX_RANK = 50
PAGE_SIZE = 13

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID", "0"))
COMMANDS_CHANNEL_ID = int(os.getenv("COMMANDS_CHANNEL_ID", "0"))
TINKERBOT_USER_ID = os.getenv("TINKERBOT_USER_ID")
RANKING_INTERVAL_MINUTES = int(os.getenv("RANKING_INTERVAL_MINUTES", "30"))
RANKING_JSON_PATH = os.getenv("RANKING_JSON_PATH", "top50_ranking.json")

CLOUDFLARE_ENDPOINT = os.getenv("CLOUDFLARE_ENDPOINT", "").strip()
CLOUDFLARE_AUTH_TOKEN = os.getenv("CLOUDFLARE_AUTH_TOKEN", "").strip()

if not DISCORD_TOKEN:
    raise RuntimeError("Missing DISCORD_TOKEN in .env")

intents = discord.Intents.default()
intents.guilds = True
intents.messages = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

def clean_content(text: str) -> str:
    text = text.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:]
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1:]
        if text.endswith("```"):
            text = text[:-3]
    return text.strip()

def parse_ranking_block(content: str):
    content = clean_content(content)
    lines = content.splitlines()
    entries = []
    rank_line_regex = re.compile(r"^\s*(\d+)\s+(.+)$")

    for line in lines:
        m = rank_line_regex.match(line)
        if not m:
            continue
        rank = int(m.group(1))
        if rank > MAX_RANK:
            continue
        rest = m.group(2).strip()
        parts = rest.split()
        if not parts:
            continue
        player = parts[0]
        score = None
        if len(parts) >= 2:
            try:
                score = float(parts[1])
            except ValueError:
                score = None
        entries.append({
            "rank": rank,
            "player": player,
            "score": score,
            "raw": line
        })
    return entries

def merge_entries(entries):
    dedup = {}
    for e in entries:
        key = e["player"].lower()
        if key not in dedup or e["rank"] < dedup[key]["rank"]:
            dedup[key] = e
    final = sorted(dedup.values(), key=lambda x: x["rank"])
    return final[:MAX_RANK]

def save_ranking_json(entries, guild_id, channel_id):
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "guild_id": str(guild_id) if guild_id else None,
        "channel_id": str(channel_id),
        "entries": entries,
    }
    tmp = RANKING_JSON_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, RANKING_JSON_PATH)
    print(f"[INFO] Ranking saved ({len(entries)} entries)")
    return payload

async def upload_to_cloudflare(payload):
    if not CLOUDFLARE_ENDPOINT:
        return
    headers = {"Content-Type": "application/json"}
    if CLOUDFLARE_AUTH_TOKEN:
        headers["Authorization"] = f"Bearer {CLOUDFLARE_AUTH_TOKEN}"
    async with aiohttp.ClientSession() as session:
        async with session.post(
            CLOUDFLARE_ENDPOINT,
            json=payload,
            headers=headers,
        ) as resp:
            print(f"[INFO] Sent to Cloudflare ({resp.status})")

async def wait_for_response(channel, after_ts):
    def check(message):
        if message.channel.id != channel.id:
            return False
        if message.created_at <= after_ts:
            return False
        if TINKERBOT_USER_ID and str(message.author.id) != str(TINKERBOT_USER_ID):
            return False
        return True
    try:
        return await bot.wait_for("message", timeout=30.0, check=check)
    except:
        return None

async def fetch_page(channel, start_rank):
    cmd = "!r" if start_rank <= 1 else f"!r {start_rank}"
    before = datetime.now(timezone.utc)
    await channel.send(cmd)
    response = await wait_for_response(channel, before)
    if not response:
        return []
    return parse_ranking_block(response.content)

async def run_full_ranking_update(trigger="auto"):
    channel = bot.get_channel(COMMANDS_CHANNEL_ID)
    if not channel:
        return 0
    all_entries = []
    start = 1
    while start <= MAX_RANK:
        page = await fetch_page(channel, start)
        if not page:
            break
        all_entries.extend(page)
        if len(page) < PAGE_SIZE:
            break
        start += PAGE_SIZE
    merged = merge_entries(all_entries)
    payload = save_ranking_json(
        merged,
        channel.guild.id if channel.guild else None,
        channel.id
    )
    await upload_to_cloudflare(payload)
    return len(merged)

@bot.event
async def on_ready():
    print(f"[INFO] Connected as {bot.user}")
    if not fetch_ranking_loop.is_running():
        fetch_ranking_loop.start()

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    if isinstance(message.channel, discord.DMChannel):
        if message.content.lower() == "!r":
            await message.channel.send("Updating ranking...")
            count = await run_full_ranking_update("dm")
            await message.channel.send(f"Ranking updated ({count} entries).")
    await bot.process_commands(message)

@tasks.loop(minutes=1)
async def fetch_ranking_loop():
    if not hasattr(fetch_ranking_loop, "counter"):
        fetch_ranking_loop.counter = 0
    fetch_ranking_loop.counter += 1
    if fetch_ranking_loop.counter < RANKING_INTERVAL_MINUTES:
        return
    fetch_ranking_loop.counter = 0
    await run_full_ranking_update("auto")

@fetch_ranking_loop.before_loop
async def before_loop():
    await bot.wait_until_ready()

if __name__ == "__main__":
    bot.run(DISCORD_TOKEN)
