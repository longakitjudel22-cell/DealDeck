import asyncio
import datetime
import io
import json
import os
from pathlib import Path
import re
import secrets
import time
import uuid
import urllib.parse

try:
    from dotenv import load_dotenv
    load_dotenv()  # reads BOT_TOKEN, GROQ_API_KEY, etc. from a .env file next to this script
except ImportError:
    pass  # python-dotenv not installed; environment variables must be set another way

import aiohttp
from aiohttp import web
import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

# ===================== CONFIGURATION =====================
# Credentials must be supplied through environment variables.
def _clean_secret(value: str) -> str:
    """Remove accidental spaces, quotes, newlines or a 'Bearer ' prefix from a pasted key."""
    value = (value or "").strip().strip('"').strip("'").strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    return value


BOT_TOKEN = _clean_secret(os.environ.get("BOT_TOKEN") or "")
GROQ_API_KEY = _clean_secret(os.environ.get("GROQ_API_KEY") or "")
DISCORD_INVITE = (os.environ.get("DISCORD_INVITE") or "").strip()
WEB_ENABLED = (os.environ.get("WEB_ENABLED") or "true").strip().lower() in ("1", "true", "yes", "on")
API_BASE_URL = (os.environ.get("API_BASE_URL") or "").strip().rstrip("/")
DISCORD_OAUTH_CLIENT_ID = _clean_secret(os.environ.get("DISCORD_OAUTH_CLIENT_ID") or "")
DISCORD_OAUTH_CLIENT_SECRET = _clean_secret(os.environ.get("DISCORD_OAUTH_CLIENT_SECRET") or "")
SITE_BASE_URL = (os.environ.get("SITE_BASE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
DISCORD_OAUTH_REDIRECT_URI = (
    os.environ.get("DISCORD_OAUTH_REDIRECT_URI")
    or (f"{SITE_BASE_URL}/auth/discord/callback" if SITE_BASE_URL else "")
).strip()

BASE_DIR = Path(__file__).resolve().parent
EXTERNAL_HTML_FILE = BASE_DIR / "index.html"
FALLBACK_HTML_FILE = BASE_DIR / "index_2.html"


def groq_ready() -> bool:
    return bool(GROQ_API_KEY) and "PASTE_YOUR" not in GROQ_API_KEY


GROQ_MODELS = [
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
]
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

ALLOWED_USER_IDS = {959814110353170502}

# Live Website Sync IDs
SERVER_GUILD_ID = 1555165750187139154
TEAM_ROLE_IDS = [1555186239848845312, 1555186908081029220, 1555188214866772058, 1555188619935875143]
BOT_TARGET_ID = 1563214051994247178
WEB_PORT = int(os.environ.get("PORT", 8080))

# AutoMod log channel + AI Ask channel
AUTOMOD_LOG_CHANNEL_ID = 1581842230707093585
ASK_CHANNEL_ID = 1581861990240886946
ASK_COOLDOWN_SECONDS = 8

# Channel where the welcome card is posted for new members
WELCOME_CHANNEL_ID = 1581825477805342740

MM_BANNER_URL = "https://media.discordapp.net/attachments/1546557800958787856/1581832073633603755/2d6738ba-5ffe-4442-be32-fa8aadd65a02.png?ex=6b208b6b&is=6b1f39eb&hm=72a28783b422fed4e77caa1ef7474e978314a0a40deed3e0c6117daa55586f9c&format=webp&quality=lossless&width=1536&height=512"

MM_ROLE_NAME = "⚖️ ┆ Verified Middleman"
ANALYST_ROLE_NAME = "📈 ┆ Market Analyst"

PING_ROLES = [
    ("🔨 Auction Pings", 0xF77F00, "🔨", "Alerts for live Dutch Auctions"),
    ("💹 Value Alerts", 0x118AB2, "💹", "Alerts for market crashes & rises"),
    ("🎉 Swap Meet Pings", 0x9D4EDD, "🎉", "Alerts for weekend Live Trade Fairs"),
]


# ===================== FALLBACK BUILT-IN WEBSITE =====================
INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>◈・DealDeck — Verified Escrow &amp; Trading Hub</title>
  <link rel="icon" type="image/webp" href="https://cdn.discordapp.com/icons/1555165750187139154/76be4e3695b0a8916a072dbf502efce2.webp" />
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;700&family=Space+Grotesk:wght@600;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg: #090a0f; --surface: #12141c; --surface-2: #181b26;
      --border: rgba(255,255,255,0.08); --gold: #FFD166; --emerald: #06D6A0;
      --cyan: #4CC9F0; --red: #EF476F; --purple: #9D4EDD; --text: #F5F7FA; --muted: #9CA3AF;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Inter', system-ui, sans-serif; background: var(--bg); color: var(--text);
      line-height: 1.6; min-height: 100vh; display: flex; flex-direction: column;
    }
    h1, h2, h3, h4 { font-family: 'Space Grotesk', system-ui, sans-serif; letter-spacing: -0.02em; }
    .mono { font-family: 'JetBrains Mono', monospace; }
    .container { max-width: 1180px; margin: 0 auto; padding: 0 22px; width: 100%; }
    main { flex: 1; padding: 38px 0 64px; }
    header {
      position: sticky; top: 0; z-index: 60; backdrop-filter: blur(16px);
      background: rgba(9,10,15,0.85); border-bottom: 1px solid var(--border);
    }
    .nav { display: flex; align-items: center; justify-content: space-between; height: 74px; gap: 16px; }
    .logo { display: flex; align-items: center; gap: 11px; color: var(--text); text-decoration: none; font-weight: 700; font-size: 1.18rem; cursor: pointer; }
    .logo img { width: 38px; height: 38px; border-radius: 10px; object-fit: cover; border: 1px solid rgba(255,209,102,0.45); }
    .nav-links { display: flex; gap: 6px; list-style: none; flex-wrap: wrap; }
    .nav-link { color: var(--muted); text-decoration: none; font-size: 0.9rem; font-weight: 500; padding: 8px 13px; border-radius: 9px; cursor: pointer; }
    .nav-link.active { color: var(--emerald); background: rgba(6,214,160,0.12); font-weight: 600; }
    .btn { display: inline-flex; align-items: center; justify-content: center; gap: 8px; padding: 10px 18px; border-radius: 11px; font-weight: 600; font-size: 0.9rem; text-decoration: none; border: 1px solid transparent; cursor: pointer; }
    .btn-primary { background: linear-gradient(135deg, var(--emerald), #04b384); color: #041610; }
    .page-view { display: none; }
    .page-view.active { display: block; }
    .card { background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 24px; margin-bottom: 18px; }
    .stats-grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 16px; }
    .stat-tile { background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px; padding: 13px 15px; }
    .stat-tile strong { display: block; font-size: 1.35rem; font-family: 'Space Grotesk', sans-serif; }
    footer { border-top: 1px solid var(--border); padding: 26px 0; text-align: center; color: var(--muted); font-size: 0.85rem; }
    @media (max-width: 800px) { .stats-grid-4 { grid-template-columns: repeat(2, 1fr); } .nav-links { display: none; } }
  </style>
</head>
<body>
  <header>
    <div class="container nav">
      <a class="logo" data-route="home">
        <img id="navServerIcon" src="https://cdn.discordapp.com/icons/1555165750187139154/76be4e3695b0a8916a072dbf502efce2.webp" alt="DealDeck Icon" />
        <span id="navServerName">◈・DealDeck</span>
      </a>
      <ul class="nav-links">
        <li><a class="nav-link active" data-route="home">Home</a></li>
        <li><a class="nav-link" data-route="bot">Bot</a></li>
        <li><a class="nav-link" data-route="team">Team</a></li>
        <li><a class="nav-link" data-route="order-book">Order Book</a></li>
      </ul>
      <a href="#" class="btn btn-primary discord-invite-link" target="_blank" rel="noopener">Join Discord ↗</a>
    </div>
  </header>
  <main class="container">
    <section class="page-view active" id="page-home">
      <div class="card">
        <h1 id="heroServerTitle">◈・DealDeck</h1>
        <p id="serverOnlineLine" style="color:var(--emerald); margin-top:6px;">● Connecting live stats...</p>
        <div class="stats-grid-4">
          <div class="stat-tile"><strong id="statMembers">--</strong><span>Total Members</span></div>
          <div class="stat-tile"><strong id="statOnline" style="color:var(--emerald);">--</strong><span>Online Now</span></div>
          <div class="stat-tile"><strong id="statChannels" style="color:var(--gold);">--</strong><span>Total Channels</span></div>
          <div class="stat-tile"><strong id="statTrades" style="color:var(--cyan);">--</strong><span>Verified Trades</span></div>
        </div>
      </div>
    </section>
    <section class="page-view" id="page-bot"><div class="card"><h2>Official DealDeck Bot</h2><p id="botName">◈ DealDeck Bot</p></div></section>
    <section class="page-view" id="page-team"><div class="card"><h2>Official Team &amp; Middlemen</h2><div id="teamGrid">Loading...</div></div></section>
    <section class="page-view" id="page-order-book"><div class="card"><h2>Order Book</h2><div id="orderList">Loading...</div></div></section>
  </main>
  <footer><div class="container"><strong id="footerName">◈・DealDeck</strong> — Verified Escrow &amp; Trading Hub</div></footer>
  <script>
    const DISCORD_INVITE = __DISCORD_INVITE__;
    const API_BASE_URL = __API_BASE_URL__;
    document.querySelectorAll(".discord-invite-link").forEach(el => el.href = DISCORD_INVITE);
    const VALID_PAGES = ["home", "bot", "team", "order-book"];
    function navigateTo(page, push = true) {
      if (!VALID_PAGES.includes(page)) page = "home";
      document.querySelectorAll(".page-view").forEach(v => v.classList.remove("active"));
      document.getElementById("page-" + page).classList.add("active");
      document.querySelectorAll(".nav-link").forEach(l => l.classList.toggle("active", l.dataset.route === page));
      if (push) window.history.pushState({ page }, "", page === "home" ? "/" : "/" + page);
    }
    document.querySelectorAll("[data-route]").forEach(el => el.addEventListener("click", e => { e.preventDefault(); navigateTo(el.dataset.route); }));
    async function loadLiveDiscordData() {
      if (!API_BASE_URL) return;
      try {
        const endpoint = API_BASE_URL.replace(/\/+$/, "") + "/api/server-data";
        const resp = await fetch(endpoint);
        if (!resp.ok) return;
        const data = await resp.json();
        if (data.server) {
          document.getElementById("heroServerTitle").textContent = data.server.name;
          document.getElementById("navServerName").textContent = data.server.name;
          document.getElementById("footerName").textContent = data.server.name;
          document.getElementById("statMembers").textContent = data.server.member_count ?? "--";
          document.getElementById("statOnline").textContent = data.server.online_count ?? "--";
          document.getElementById("statChannels").textContent = data.server.channel_count ?? "--";
          document.getElementById("statTrades").textContent = data.verified_trades ?? "0";
          document.getElementById("serverOnlineLine").textContent = `● ${data.server.online_count ?? 0} Online • ${data.server.member_count ?? 0} Members`;
        }
        if (data.bot) document.getElementById("botName").textContent = `${data.bot.name} (${data.bot.ping_ms ?? 0}ms)`;
      } catch (_) {}
    }
    loadLiveDiscordData();
    setInterval(loadLiveDiscordData, 20000);
  </script>
</body>
</html>"""


# ===================== SAFE DATA STORAGE =====================
DEFAULT_SCHEMA = {
    "users": {}, "tickets": {}, "orders": {}, "vouches": [],
    "website_trades": [],
    "scammers": {}, "watches": {}, "mm_duty": [], "counters": {},
    "settings": {
        "automod": True, "happy_hour": False, "automod_whitelist": [],
        "automod_whitelist_roles": [],
    },
    "strikes": {}, "mod_logs": {}, "automod_stats": {}, "appeals": {},
    "server_registry": {}, "server_reports": {},
    "ticket_counter": 0, "order_counter": 0, "website_trade_counter": 0, "values": [],
    "value_watches": [], "value_history": [],
}


def _fresh_defaults() -> dict:
    return json.loads(json.dumps(DEFAULT_SCHEMA))


def resolve_data_path() -> str:
    local_path = str(BASE_DIR / "dealdeck_data.json")
    try:
        if os.path.exists(local_path):
            with open(local_path, "a", encoding="utf-8"):
                pass
        else:
            with open(local_path, "w", encoding="utf-8") as f:
                json.dump(_fresh_defaults(), f, indent=2)
        return local_path
    except Exception:
        base_dir = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        safe_dir = os.path.join(base_dir, "DealDeckBot")
        os.makedirs(safe_dir, exist_ok=True)
        return os.path.join(safe_dir, "dealdeck_data.json")


DATA_FILE = resolve_data_path()


def load_data() -> dict:
    defaults = _fresh_defaults()
    if not os.path.exists(DATA_FILE):
        return defaults
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        for k, v in defaults.items():
            if k not in loaded:
                loaded[k] = v
        return loaded
    except Exception:
        return defaults


def save_data(data: dict):
    global DATA_FILE
    tmp_path = DATA_FILE + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp_path, DATA_FILE)
    except PermissionError:
        base_dir = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        safe_dir = os.path.join(base_dir, "DealDeckBot")
        os.makedirs(safe_dir, exist_ok=True)
        DATA_FILE = os.path.join(safe_dir, "dealdeck_data.json")
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


USER_DEFAULTS = {"trades": 0, "mm_trades": 0, "points": 0, "coins": 0, "streak": 0, "last_daily": 0, "fast_pass": 0}


def get_user_record(data: dict, uid: str) -> dict:
    if uid not in data["users"]:
        data["users"][uid] = dict(USER_DEFAULTS)
    for k, v in USER_DEFAULTS.items():
        data["users"][uid].setdefault(k, v)
    return data["users"][uid]


def get_trust_tier(points: int) -> tuple:
    if points >= 250:
        return "💎 Verified Whale", 0x9D4EDD
    elif points >= 100:
        return "⚡ Trusted Trader", 0x06D6A0
    elif points >= 30:
        return "🛒 Active Trader", 0x4CC9F0
    return "🌱 New Trader", 0xFFD166


def reserve_ticket(opener_id: int, use_fast_pass: bool = False) -> tuple:
    data = load_data()
    data["ticket_counter"] += 1
    t_num = data["ticket_counter"]
    used = False
    if use_fast_pass:
        rec = get_user_record(data, str(opener_id))
        if rec["fast_pass"] > 0:
            rec["fast_pass"] -= 1
            used = True
    save_data(data)
    return t_num, used


def register_ticket(channel_id: int, info: dict):
    data = load_data()
    data["tickets"][str(channel_id)] = info
    save_data(data)


# ===================== HELPERS =====================
def is_owner_or_allowed(interaction: discord.Interaction) -> bool:
    guild = interaction.guild
    return bool(guild and (interaction.user.id == guild.owner_id or interaction.user.id in ALLOWED_USER_IDS))


def is_staff_or_mm(member, guild: discord.Guild) -> bool:
    if not isinstance(member, discord.Member):
        return False
    if member.id == guild.owner_id or member.id in ALLOWED_USER_IDS or member.guild_permissions.administrator:
        return True
    return any(any(k in r.name.lower() for k in ("middleman", "admin", "founder")) for r in member.roles)


def is_analyst_or_staff(member, guild: discord.Guild) -> bool:
    if is_staff_or_mm(member, guild):
        return True
    return isinstance(member, discord.Member) and any("analyst" in r.name.lower() for r in member.roles)


def find_channel_by_keyword(guild: discord.Guild, keyword: str):
    kw = keyword.lower()
    for ch in guild.text_channels:
        if kw in ch.name.lower():
            return ch
    for ch in guild.forums:
        if kw in ch.name.lower():
            return ch
    return None


async def get_or_create_role(guild: discord.Guild, name: str, color_hex: int):
    role = discord.utils.get(guild.roles, name=name)
    if role:
        return role
    try:
        return await guild.create_role(name=name, colour=discord.Colour(color_hex), mentionable=True)
    except Exception:
        return None


async def fetch_image_file(url: str, filename: str):
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    return discord.File(io.BytesIO(await resp.read()), filename=filename)
    except Exception:
        pass
    return None


async def get_ticket_category(guild: discord.Guild) -> discord.CategoryChannel:
    for cat in guild.categories:
        if "tickets" in cat.name.lower():
            return cat
    return await guild.create_category("✦・ACTIVE TICKETS")


async def resolve_member(guild: discord.Guild, raw: str):
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) >= 17:
        try:
            return guild.get_member(int(digits)) or await guild.fetch_member(int(digits))
        except Exception:
            pass
    name = (raw or "").strip().lstrip("@").lower()
    if name:
        return discord.utils.find(lambda m: m.name.lower() == name or m.display_name.lower() == name, guild.members)
    return None


async def check_and_promote_member(guild: discord.Guild, user_id: int, points: int):
    member = guild.get_member(user_id)
    if not member:
        return
    promoted_role_name, role_color = None, 0xFFD166
    if points >= 250:
        promoted_role_name, role_color = "💎 Verified Whale", 0x9D4EDD
    elif points >= 100:
        promoted_role_name, role_color = "⚡ Trusted Trader", 0x06D6A0
    if not promoted_role_name:
        return

    role = await get_or_create_role(guild, promoted_role_name, role_color)
    if role and role not in member.roles:
        try:
            await member.add_roles(role, reason="DealDeck Trust Tier Milestone")
            ch = find_channel_by_keyword(guild, "general") or find_channel_by_keyword(guild, "vouch")
            if isinstance(ch, discord.TextChannel):
                card = ui.LayoutView(timeout=None)
                card.add_item(
                    ui.Container(
                        ui.Section(
                            ui.TextDisplay(f"## 🏆 ━━〔 TIER PROMOTION 〕━━ 🏆\nCongratulations {member.mention}! You reached **{points} Trust Points** and unlocked **{promoted_role_name}**!"),
                            accessory=ui.Thumbnail(member.display_avatar.url),
                        ),
                        accent_colour=role_color,
                    )
                )
                await ch.send(view=card)
        except Exception:
            pass


# ===================== GROQ AI CORE =====================
_groq_last_error = {"text": None, "ts": 0}


async def groq_chat(messages: list, max_tokens: int = 300, temperature: float = 0.2,
                    json_mode: bool = False, timeout: int = 15) -> tuple:
    if not groq_ready():
        return None, "No Groq API key set"

    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    last_err = "Unknown error"

    for model in GROQ_MODELS:
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if "gpt-oss" in model:
            payload["reasoning_effort"] = "low"
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        for attempt in range(2):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        GROQ_URL, headers=headers, json=payload,
                        timeout=aiohttp.ClientTimeout(total=timeout),
                    ) as resp:
                        body = await resp.text()
                        if resp.status == 200:
                            try:
                                content = json.loads(body)["choices"][0]["message"]["content"]
                            except Exception:
                                last_err = f"Bad response format from {model}: {body[:200]}"
                                print(f"[Groq Error] {last_err}")
                                break
                            if content and content.strip():
                                _groq_last_error["text"] = None
                                return content.strip(), None
                            last_err = f"Empty reply from {model}"
                            break

                        last_err = f"HTTP {resp.status} on {model}: {body[:300]}"
                        print(f"[Groq Error] {last_err}")

                        if resp.status in (401, 403):
                            _groq_last_error.update(text=last_err, ts=time.time())
                            return None, last_err
                        if resp.status == 429 or resp.status >= 500:
                            if attempt == 0:
                                await asyncio.sleep(1.5)
                                continue
                        break
            except asyncio.TimeoutError:
                last_err = f"Timeout on {model} (>{timeout}s)"
                print(f"[Groq Error] {last_err}")
                break
            except aiohttp.ClientError as e:
                last_err = f"Network error on {model}: {e!r}"
                print(f"[Groq Error] {last_err}")
                break
            except Exception as e:
                last_err = f"Unexpected error on {model}: {e!r}"
                print(f"[Groq Error] {last_err}")
                break

    _groq_last_error.update(text=last_err, ts=time.time())
    return None, last_err


# ===================== AUTOMOD ENGINE =====================
AUTOMOD_AI_ENABLED = groq_ready()
AUTO_DELETE_BAD_WORDS = True
ALLOWED_LINK_DOMAINS = []
STRIKE_EXPIRY_DAYS = 30
BAD_WORD_TIMEOUT_THRESHOLD = 5
BAD_WORD_TIMEOUT_MINUTES = 5
AUTO_FLAG_SCAM_VIOLATIONS = 3
SCAM_CATEGORIES = {"SCAM", "FAKE_MM"}

BAD_WORDS = [
    "fuck", "motherfucker", "shit", "bullshit", "bitch", "asshole", "bastard", "cunt", "pussy",
    "slut", "whore", "nigger", "nigga", "faggot", "retard",
    "putang ina", "putangina", "tangina", "tang ina", "potangina", "kingina", "gago", "gaga",
    "tarantado", "ulol", "puta", "pakyu", "pakshet", "punyeta", "lintik", "bobo", "bwisit",
    "buwisit", "hayop ka", "hinayupak", "leche",
    "yawa", "pisti", "piste", "bogo", "giatay", "animal ka",
]

_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})
_SUFFIX = r"(?:ing|in|er|ers|ed|es|ly|s|y)?"


def _word_pattern(word: str) -> str:
    parts = [r"\s*" if ch == " " else re.escape(ch) + "+" for ch in word.lower()]
    return r"(?<![a-z])" + r"[^a-z\s]*".join(parts) + _SUFFIX + r"(?![a-z])"


_BASE_BAD_RE = re.compile("|".join(_word_pattern(w) for w in BAD_WORDS))


def normalize_for_filter(text: str) -> str:
    text = re.sub(r"<[^>\s]+>", " ", text)
    text = text.lower().translate(_LEET)
    return re.sub(r"\s+", " ", text)


def find_bad_word(text: str):
    norm = normalize_for_filter(text)
    m = _BASE_BAD_RE.search(norm)
    if m:
        return m.group(0).strip()
    return None


_URL_RE = re.compile(
    r"(?:https?://|www\.)\S+"
    r"|discord(?:app)?\s*\.\s*(?:gg|com/invite)\S*"
    r"|[a-z0-9][a-z0-9\-]{1,61}\.(?:com|net|org|gg|io|xyz|ru|tv|ly|app|dev|link|click|top|site|online|store|shop|club|info|biz|gift|vip|cc|ph)(?:/\S*)?",
    re.IGNORECASE,
)


def contains_link(text: str) -> bool:
    for m in _URL_RE.finditer(text):
        found = m.group(0).lower()
        if any(d.lower() in found for d in ALLOWED_LINK_DOMAINS):
            continue
        return True
    return False


SCAM_PHRASE_PATTERNS = [re.compile(p, re.I) for p in (
    r"nitro-?free", r"free\s+nitro", r"robux-?free", r"free\s+robux", r"steam\s*gift",
    r"verify\s+your\s+(account|wallet)", r"seed\s*phrase", r"grabify", r"iplogger",
)]

FAKE_MM_PATTERNS = [re.compile(p, re.I) for p in (
    r"(i|im|i'?m|ill|i'?ll|i\s+will|i\s+can)\s+(also\s+)?(be|do|act\s+as|serve\s+as)\s+(as\s+)?(your|ur|the|an?)?\s*(mm|middle\s?man|escrow)",
    r"(mm|middle\s?man|escrow)\s+(for|to)\s+(you|u|ya)",
    r"trust\s+me.{0,40}(go|send)\s+first",
    r"(go|send)\s+first.{0,40}trust\s+me",
    r"i\s*(am|'?m)\s+(an?\s+)?(official|verified|trusted|real)\s+(mm|middle\s?man|staff|admin)",
)]

REMINDER_PATTERNS = [re.compile(p, re.I) for p in (
    r"(dm|pm)\s+me",
    r"message\s+me\s+(privately|in\s+dms?)",
    r"(trade|deal)\s+(in|thru|through|via)\s+(dms?|pms?|private)",
    r"add\s+me",
    r"(you|u)\s+(go|send)\s+first",
    r"go\s+first",
    r"(i'?ll|ill)\s+dm\s+(you|u)",
    r"(pm|dm|chat)\s+(mo|nyo)\s+(ako|me)",
    r"i-?(dm|pm)\s+(mo\s+)?(ako|ko)",
)]


def matches_any(patterns, text: str) -> bool:
    return any(p.search(text) for p in patterns)


def active_strikes(data: dict, uid: str) -> list:
    cutoff = time.time() - STRIKE_EXPIRY_DAYS * 86400
    return [s for s in data.get("strikes", {}).get(uid, []) if s.get("ts", 0) >= cutoff]


def add_strike(data: dict, uid: str, category: str, reason: str, weight: int = 1) -> tuple:
    lst = active_strikes(data, uid)
    sid = int(time.time() * 1000)
    lst.append({"id": sid, "ts": time.time(), "cat": category, "reason": reason[:150], "w": weight})
    data.setdefault("strikes", {})[uid] = lst
    total = sum(s.get("w", 1) for s in lst)
    scam_count = sum(1 for s in lst if s.get("cat") in SCAM_CATEGORIES)
    return sid, total, scam_count


def remove_strike(data: dict, uid: str, strike_id=None) -> bool:
    lst = data.get("strikes", {}).get(uid, [])
    if not lst:
        return False
    if strike_id:
        new = [s for s in lst if s.get("id") != strike_id]
        if len(new) == len(lst):
            return False
    else:
        new = lst[:-1]
    data["strikes"][uid] = new
    return True


def new_stats(date_str: str) -> dict:
    return {"date": date_str, "actions": 0, "reasons": {}, "users": {}}


def record_stat(data: dict, category: str, uid: str):
    st = data.get("automod_stats") or {}
    if not st.get("date"):
        st = new_stats(datetime.date.today().isoformat())
    st["actions"] = st.get("actions", 0) + 1
    reasons = st.setdefault("reasons", {})
    reasons[category] = reasons.get(category, 0) + 1
    users = st.setdefault("users", {})
    users[uid] = users.get(uid, 0) + 1
    data["automod_stats"] = st


def is_automod_exempt_channel(channel, data: dict, member=None) -> bool:
    if str(channel.id) in data.get("tickets", {}):
        return True
    whitelist = data.get("settings", {}).get("automod_whitelist", [])
    if channel.id in whitelist:
        return True
    parent_id = getattr(channel, "parent_id", None)
    if parent_id and parent_id in whitelist:
        return True
    exempt_roles = data.get("settings", {}).get("automod_whitelist_roles", [])
    if member and any(role.id in exempt_roles for role in getattr(member, "roles", [])):
        return True
    return "staff" in (getattr(channel, "name", "") or "").lower()


def get_mod_log_channel(guild):
    ch = guild.get_channel(AUTOMOD_LOG_CHANNEL_ID)
    if isinstance(ch, discord.TextChannel):
        return ch
    for kw in ("automod", "mod-log", "ticket-logs", "scammer"):
        ch = find_channel_by_keyword(guild, kw)
        if isinstance(ch, discord.TextChannel):
            return ch
    return None


def parse_discord_invite(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError("Enter a Discord invite link or code.")
    parsed = urllib.parse.urlparse(value if "://" in value else f"https://{value}")
    host = (parsed.hostname or "").lower()
    if host not in {"discord.gg", "www.discord.gg", "discord.com", "www.discord.com", "discordapp.com", "www.discordapp.com"}:
        raise ValueError("Only Discord invite links are supported.")
    parts = [part for part in parsed.path.split("/") if part]
    if host.endswith("discord.gg"):
        code = parts[0] if parts else ""
    else:
        code = parts[1] if len(parts) >= 2 and parts[0].lower() == "invite" else ""
    if not re.fullmatch(r"[A-Za-z0-9-]{2,64}", code):
        raise ValueError("That doesn't look like a valid Discord invite.")
    return code


def _guild_asset_url(asset_type: str, guild_id: int, asset_hash) -> str:
    if not asset_hash:
        return ""
    if hasattr(asset_hash, "url"):
        return str(asset_hash.url)
    digest = str(asset_hash)
    extension = "gif" if digest.startswith("a_") else "png"
    size = 1024 if asset_type == "banners" else 256
    return f"https://cdn.discordapp.com/{asset_type}/{guild_id}/{digest}.{extension}?size={size}"


async def fetch_server_invite_metadata(raw: str) -> dict:
    code = parse_discord_invite(raw)
    invite = await bot.fetch_invite(code, with_counts=True)
    guild = invite.guild
    if guild is None:
        raise ValueError("That invite doesn't point to a Discord server.")
    guild_id = int(guild.id)
    shared_guild = bot.get_guild(guild_id)
    return {
        "id": guild_id,
        "name": str(guild.name)[:100],
        "icon_url": _guild_asset_url("icons", guild_id, getattr(guild, "icon", None)),
        "banner_url": _guild_asset_url("banners", guild_id, getattr(guild, "banner", None)),
        "created_at": discord.utils.snowflake_time(guild_id).isoformat(),
        "owner_id": shared_guild.owner_id if shared_guild else None,
        "invite_code": code,
    }


def build_server_status_embed(metadata: dict, record: dict = None, pending_reports: int = 0,
                              reporter_ids=None) -> discord.Embed:
    record = record or {}
    reporter_ids = list(dict.fromkeys(reporter_ids or []))
    status = record.get("status", "unreported")
    server_name = discord.utils.escape_markdown(
        discord.utils.escape_mentions(str(metadata["name"]))
    )
    labels = {
        "unreported": (f"{server_name} is not reported", 0x5C9C59),
        "pending": (f"{server_name} is pending review", 0xD6A33A),
        "scam": ("Scam Server", 0xA52A2A),
        "trusted": (f"{server_name} is a trusted server", 0x80BFFF),
    }
    title, color = labels.get(status, labels["unreported"])
    embed = discord.Embed(
        title=title,
        color=color,
    )

    if status == "scam":
        embed.add_field(name="Server Name", value=server_name, inline=True)
    else:
        embed.add_field(name="Server", value=server_name, inline=True)
    embed.add_field(name="ID", value=f"`{metadata['id']}`", inline=True)
    if status == "scam" and record.get("reviewed_at"):
        added_at = int(record["reviewed_at"])
        embed.add_field(name="Added On", value=f"<t:{added_at}:D>", inline=True)
    else:
        created_at = int(datetime.datetime.fromisoformat(metadata["created_at"]).timestamp())
        embed.add_field(name="Server Created", value=f"<t:{created_at}:D>", inline=True)

    if status == "scam":
        owner_id = metadata.get("owner_id")
        owner_value = f"<@{owner_id}> (`{owner_id}`)" if owner_id else "Unavailable — the bot is not a member of this server."
        embed.add_field(name="Owner", value=owner_value, inline=True)
        if record.get("reviewed_by"):
            embed.add_field(name="DealDeck Staff", value=f"<@{record['reviewed_by']}>", inline=True)
        if reporter_ids:
            reporter_text = ", ".join(f"<@{uid}>" for uid in reporter_ids[:5])
            if len(reporter_ids) > 5:
                reporter_text += f" and {len(reporter_ids) - 5} more"
            embed.add_field(name="Reported by", value=reporter_text, inline=True)
        if record.get("reason"):
            embed.add_field(name="Reason(s)", value=discord.utils.escape_mentions(str(record["reason"])[:500]), inline=False)
    elif status == "trusted" and record.get("reviewed_by"):
        embed.add_field(name="Reviewed by", value=f"<@{record['reviewed_by']}>", inline=False)
    elif status == "pending" and reporter_ids:
        embed.add_field(
            name="Reported by",
            value=", ".join(f"<@{uid}>" for uid in reporter_ids[:5]),
            inline=False,
        )

    if pending_reports:
        embed.add_field(name="Pending Reports", value=f"`{pending_reports}`", inline=False)

    icon_url = metadata.get("icon_url")
    if icon_url:
        embed.set_thumbnail(url=icon_url)
    banner_url = metadata.get("banner_url")
    if banner_url:
        embed.set_image(url=banner_url)
    footer_text = {
        "unreported": "☆ This does not mean the server is trusted",
        "pending": "☆ Reports are awaiting owner review",
        "scam": "Owner-reviewed registry • Check the reported reason",
        "trusted": "☆ Owner-reviewed status • Always verify independently",
    }
    embed.set_footer(text=footer_text.get(status, footer_text["unreported"]))
    return embed


def staff_members(guild) -> list:
    found = {}
    for rid in TEAM_ROLE_IDS:
        role = guild.get_role(rid)
        if role:
            for m in role.members:
                if not m.bot:
                    found[m.id] = m
    mm_role = discord.utils.get(guild.roles, name=MM_ROLE_NAME)
    if mm_role:
        for m in mm_role.members:
            if not m.bot:
                found[m.id] = m
    return list(found.values())


_FAKE_NAME_WORDS = ("middleman", "officialmm", "verifiedmm", "escrowofficial")


def _norm_name(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower().translate(_LEET))


def detect_impersonation(member, guild):
    if member.bot or is_staff_or_mm(member, guild):
        return None
    mine = {n for n in (_norm_name(member.display_name), _norm_name(member.name)) if n}
    for n in mine:
        if any(w in n for w in _FAKE_NAME_WORDS):
            return "Name pretends to be a Middleman"
    my_avatar = member.avatar.key if member.avatar else None
    for s in staff_members(guild):
        if s.id == member.id:
            continue
        staff_names = {x for x in (_norm_name(s.display_name), _norm_name(s.name)) if len(x) >= 4}
        for a in mine:
            for b in staff_names:
                if a == b or (a.startswith(b) and len(a) - len(b) <= 2):
                    return f"Name copies staff member {s} ({s.id})"
        if my_avatar and s.avatar and s.avatar.key == my_avatar:
            return f"Same profile picture as staff member {s} ({s.id})"
    return None


AI_CATEGORIES = {"NONE", "PROFANITY", "SCAM", "FAKE_MM", "FAKE_VOUCH", "DM_BAIT"}


async def groq_automod_check(text: str) -> dict:
    if not groq_ready():
        return {"action": "ALLOW", "category": "NONE", "reason": "No Groq key"}

    system_prompt = (
        "You are a Discord moderation AI for DealDeck, a safe cross-trading server. "
        "Members write in English, Tagalog, Bisaya/Cebuano, or mixed Taglish. "
        'Reply ONLY with valid JSON: {"action": "ALLOW" | "WARN" | "DELETE_TIMEOUT", '
        '"category": "NONE" | "PROFANITY" | "SCAM" | "FAKE_MM" | "FAKE_VOUCH" | "DM_BAIT", "reason": "short reason"}. '
        "When unsure, ALLOW."
    )
    text_out, err = await groq_chat(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": text[:600]}],
        max_tokens=500, temperature=0.1, json_mode=True, timeout=12,
    )
    if not text_out:
        return {"action": "ALLOW", "category": "NONE", "reason": err or "AI unavailable"}
    try:
        parsed = json.loads(text_out)
        action = parsed.get("action", "ALLOW")
        if action not in ("ALLOW", "WARN", "DELETE_TIMEOUT"):
            action = "ALLOW"
        category = str(parsed.get("category", "NONE")).upper()
        if category not in AI_CATEGORIES:
            category = "NONE"
        reason = str(parsed.get("reason", "Flagged by AI AutoMod"))[:150].replace("`", "'")
        return {"action": action, "category": category, "reason": reason}
    except Exception:
        return {"action": "ALLOW", "category": "NONE", "reason": "Bad AI JSON"}


SERVER_KNOWLEDGE = """
DealDeck is a safe cross-trading server with Verified Middlemen (MMs).
- How MM works: both traders agree on items first, then open a ticket in the request-mm channel with the
  Request Middleman button. Both sign the Digital Trade Contract, a Verified MM claims the ticket and holds
  the items, then releases them and posts a vouch. Both traders earn Trust Points and Deck Coins.
- Safety: never trade or go first in DMs. Only trust Verified Middleman role holders, and check their User ID
  on the website Team page.
- Insurance Vault covers confirmed Middleman errors inside an official logged ticket. It does NOT cover DM
  deals, impersonators, outside links, or normal price changes.
- Orders: use /post_order to list a Buy or Sell order; others click Accept to open an MM ticket.
"""

_ask_cooldown = {}


def build_live_server_info(guild) -> str:
    """Builds a live snapshot of the server (owner, team, MMs, roles, channels, stats) for the AI helper."""
    if guild is None:
        return "No live server data available."
    data = load_data()
    duty = set(data.get("mm_duty", []))
    lines = []

    owner = guild.owner or guild.get_member(guild.owner_id)
    lines.append(f"Server name: {guild.name}")
    if owner:
        lines.append(f"Server owner / founder: {owner.display_name} (username: {owner.name})")
    else:
        lines.append(f"Server owner ID: {guild.owner_id}")
    online = sum(1 for m in guild.members if m.status != discord.Status.offline)
    lines.append(f"Total members: {guild.member_count} (about {online} online now)")
    lines.append(f"Server boosts: {guild.premium_subscription_count} (tier {guild.premium_tier})")

    def fmt_members(members) -> str:
        parts = []
        for m in members:
            if m.bot:
                continue
            tag = " [on duty]" if m.id in duty else ""
            parts.append(f"{m.display_name} (@{m.name}, ID {m.id}){tag}")
        return ", ".join(parts)[:600] or "none"

    for rid in TEAM_ROLE_IDS:
        role = guild.get_role(rid)
        if role:
            lines.append(f"Team role '{role.name}': {fmt_members(role.members)}")

    mm_role = discord.utils.get(guild.roles, name=MM_ROLE_NAME)
    if mm_role:
        lines.append(f"Verified Middlemen ('{mm_role.name}'): {fmt_members(mm_role.members)}")
    analyst_role = discord.utils.get(guild.roles, name=ANALYST_ROLE_NAME)
    if analyst_role:
        lines.append(f"Market Analysts ('{analyst_role.name}'): {fmt_members(analyst_role.members)}")

    role_bits = [f"{r.name} ({len(r.members)})" for r in reversed(guild.roles) if not r.is_default() and not r.managed][:25]
    if role_bits:
        lines.append("Server roles (member count): " + ", ".join(role_bits))

    chan_names = [c.name for c in guild.text_channels][:40] + [f.name for f in guild.forums][:10]
    if chan_names:
        lines.append("Channels: " + ", ".join(chan_names))

    total_trades = sum(u.get("trades", 0) for u in data.get("users", {}).values()) // 2
    lines.append(f"Verified trades completed: {total_trades}")
    lines.append(f"Open tickets right now: {len(data.get('tickets', {}))}")
    lines.append(f"Open orders in the order book: {len(data.get('orders', {}))}")
    lines.append(f"Users on the scammer watch list: {len(data.get('scammers', {}))}")
    lines.append(f"Happy Hour (2x rewards) active: {'yes' if data.get('settings', {}).get('happy_hour') else 'no'}")
    lines.append(
        "Member commands: /post_order, /trust, /daily, /shop, /watch, /appeal, /value item, /value list, "
        "/trade_check, /value_watch, /value_unwatch, /value_watches, /value_history. "
        "In the AI channel, compare a trade with: Game: MM2; Give: item list; Get: item list. "
        "Owner commands: /allitem, /value_panel. "
        "Staff commands: /mm_duty, /flag_scammer, /strikes, /auction, /post_value."
    )
    return "\n".join(lines)[:3500]


# ===================== ITEM VALUE LOOKUP (Traderie + server data) =====================
# Traderie's JSON endpoint is undocumented; treat it as best-effort and keep server-posted values as a fallback.
TRADERIE_GAME = (os.environ.get("TRADERIE_GAME") or "").strip().strip("/")
TRADERIE_SEARCH_URL = (os.environ.get("TRADERIE_SEARCH_URL") or "").strip()
TRADERIE_GAMES = {
    "mm2": ("Murder Mystery 2", ("mm2", "murder mystery 2", "murder mystery")),
    "adoptme": ("Adopt Me", ("adopt me", "adoptme")),
    "baddies": ("Baddies", ("baddies",)),
    "bladeball": ("Blade Ball", ("blade ball", "bladeball")),
    "petsimulator99": ("Pet Simulator 99", ("pet simulator 99", "petsimulator99", "ps99")),
    "animeadventures": ("Anime Adventures", ("anime adventures", "animeadventures")),
}

_VALUE_RE = re.compile(
    r"\b(value|values|worth|price|prices|how much|magkano|pila|presyo|rate|rates|cost|demand|valuation)\b", re.I
)
_FILLER_RE = re.compile(
    r"\b(what|whats|what's|is|the|of|a|an|for|my|your|how|much|does|do|it|this|that|to|me|can|you|tell|check|"
    r"please|pls|po|ang|ng|sa|current|now|today|in|on|at|and|or|are|be|i|im|i'm|want|know|value|values|worth|"
    r"price|prices|magkano|pila|presyo|rate|rates|cost|demand|valuation)\b",
    re.I,
)
_VALUE_KEYS = ("user_value", "value", "price", "avg_price", "avgPrice", "average_price", "median", "community_value", "rap")
VALUE_HISTORY_RETENTION_SECONDS = 90 * 24 * 60 * 60
VALUE_HISTORY_MAX_ENTRIES = 10000
MAX_VALUE_WATCHES_PER_USER = 10
TRADERIE_CATALOG_CACHE_TTL = 15 * 60
TRADERIE_CATALOG_PAGE_SIZE = 24
TRADERIE_CATALOG_MAX_PAGES = 250
VALUE_LIST_ITEMS_PER_PAGE = 6
VALUE_LIST_PAGES_PER_WINDOW = 4
DISCORD_EMBED_TEXT_LIMIT = 6000
VALUE_AUTOCOMPLETE_CACHE_TTL = 30
TRADERIE_ADOPTME_VARIANT_CACHE_TTL = 15 * 60
WEBSITE_VALUE_CACHE_TTL = 60
ROBLOX_PROFILE_CACHE_TTL = 5 * 60
WEB_SESSION_TTL = 24 * 60 * 60
WEB_TRADE_COOLDOWN_SECONDS = 30
WEB_MAX_ACTIVE_TRADES = 3
_traderie_catalog_cache = {}
_traderie_autocomplete_cache = {}
_traderie_adoptme_variant_cache = None
_website_value_cache = {}
_roblox_profile_cache = {}


def _normalize_game_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _detect_traderie_game(text: str):
    normalized = _normalize_game_text(text)
    for slug, (label, aliases) in TRADERIE_GAMES.items():
        for alias in sorted(aliases, key=len, reverse=True):
            normalized_alias = _normalize_game_text(alias)
            if re.search(rf"(?<!\w){re.escape(normalized_alias)}(?!\w)", normalized):
                return slug, label, alias
    return None


def _resolve_traderie_game(game: str = None, text: str = ""):
    if game and game.lower() == "other":
        return None
    if game and game.lower() != "auto":
        selected = _normalize_game_text(game)
        for slug, (label, aliases) in TRADERIE_GAMES.items():
            if selected in {_normalize_game_text(slug), _normalize_game_text(label)} | {
                _normalize_game_text(alias) for alias in aliases
            }:
                return slug, label, None
        return game.strip().strip("/")
    detected = _detect_traderie_game(text)
    if detected:
        return detected
    if TRADERIE_GAME:
        return TRADERIE_GAME, TRADERIE_GAME, None
    return None


def traderie_game_url(game: str = None, text: str = "") -> str:
    if game and game.lower() == "other":
        return ""
    game_info = _resolve_traderie_game(game, text)
    game_slug = game_info[0] if isinstance(game_info, tuple) else game_info
    if not game_slug:
        return "https://traderie.com/"
    return f"https://traderie.com/{urllib.parse.quote(game_slug, safe='')}"


def _safe_embed_image_url(raw_url: str) -> str:
    if not raw_url or len(raw_url) > 2048:
        return ""
    try:
        parsed = urllib.parse.urlsplit(raw_url.strip())
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or any(character.isspace() for character in parsed.netloc)
        ):
            return ""
        parsed.port
    except ValueError:
        return ""

    def encode_component(value: str, safe: str) -> str:
        value = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", value)
        return urllib.parse.quote(value, safe=safe)

    path = encode_component(parsed.path, "/%:@!$&'()*+,;=-._~")
    query = encode_component(parsed.query, "=&?/:@!$'()*+,;%-._~")
    fragment = encode_component(parsed.fragment, "=&?/:@!$'()*+,;%-._~")
    return urllib.parse.urlunsplit((parsed.scheme.lower(), parsed.netloc, path, query, fragment))


def _oauth_is_configured() -> bool:
    try:
        redirect = urllib.parse.urlsplit(DISCORD_OAUTH_REDIRECT_URI)
    except ValueError:
        return False
    callback_origin = f"{redirect.scheme}://{redirect.netloc}"
    return bool(
        DISCORD_OAUTH_CLIENT_ID
        and DISCORD_OAUTH_CLIENT_SECRET
        and redirect.path == "/auth/discord/callback"
        and not redirect.query
        and not redirect.fragment
        and _site_origin()
        and _site_origin() == callback_origin
    )


def _site_origin() -> str:
    configured_url = SITE_BASE_URL or DISCORD_OAUTH_REDIRECT_URI
    try:
        parsed = urllib.parse.urlsplit(configured_url)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}"


def _valid_roblox_username(username: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_]{3,20}", username or ""))


async def roblox_profile_lookup(username: str) -> tuple:
    username = (username or "").strip()
    if not _valid_roblox_username(username):
        return None, "Enter a valid Roblox username (3-20 letters, numbers, or underscores)."

    cache_key = username.casefold()
    now = time.monotonic()
    cached = _roblox_profile_cache.get(cache_key)
    if cached and now - cached[0] < ROBLOX_PROFILE_CACHE_TTL:
        return cached[1], "ok"

    timeout = aiohttp.ClientTimeout(total=8)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                "https://users.roblox.com/v1/usernames/users",
                json={"usernames": [username], "excludeBannedUsers": True},
            ) as response:
                if response.status == 429:
                    return None, "Roblox profile lookup is busy. Please try again shortly."
                if response.status != 200:
                    print(f"[Website Roblox] Username lookup returned HTTP {response.status}")
                    return None, "Roblox profile lookup failed. Please try again."
                payload = await response.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as exc:
        print(f"[Website Roblox] Username lookup failed: {exc!r}")
        return None, "Roblox profile lookup failed. Please try again."

    matches = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(matches, list) or not matches or not isinstance(matches[0], dict):
        return None, "Roblox username was not found."

    user = matches[0]
    user_id = user.get("id")
    canonical_name = user.get("name")
    if not isinstance(user_id, int) or not isinstance(canonical_name, str):
        return None, "Roblox returned an invalid profile."

    avatar_url = ""
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                "https://thumbnails.roblox.com/v1/users/avatar-headshot",
                params={
                    "userIds": str(user_id),
                    "size": "150x150",
                    "format": "Png",
                    "isCircular": "false",
                },
            ) as response:
                if response.status == 200:
                    payload = await response.json(content_type=None)
                    images = payload.get("data") if isinstance(payload, dict) else None
                    if isinstance(images, list) and images and isinstance(images[0], dict):
                        avatar_url = _safe_embed_image_url(images[0].get("imageUrl", ""))
                else:
                    print(f"[Website Roblox] Avatar lookup returned HTTP {response.status}")
    except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as exc:
        print(f"[Website Roblox] Avatar lookup failed: {exc!r}")

    profile = {
        "user_id": user_id,
        "username": canonical_name[:20],
        "display_name": str(user.get("displayName") or canonical_name)[:40],
        "profile_url": f"https://www.roblox.com/users/{user_id}/profile",
        "avatar_url": avatar_url,
    }
    if len(_roblox_profile_cache) >= 500:
        oldest_key = min(_roblox_profile_cache, key=lambda key: _roblox_profile_cache[key][0])
        _roblox_profile_cache.pop(oldest_key, None)
    _roblox_profile_cache[cache_key] = (now, profile)
    return profile, "ok"


def is_value_question(text: str) -> bool:
    return bool(_VALUE_RE.search(text or ""))


def extract_item_query(text: str) -> str:
    q = re.sub(r"[^\w\s'\-]", " ", text or "")
    q = _FILLER_RE.sub(" ", q)
    return re.sub(r"\s+", " ", q).strip()[:60]


def _traderie_search_query(query: str) -> str:
    query = re.sub(
        r"\b(?:mfr|nfr|mega\s+neon\s+fly\s+ride|neon\s+fly\s+ride)\b",
        " ",
        query or "",
        flags=re.I,
    )
    query = re.sub(r"\[\s*\]|\(\s*\)", " ", query)
    return re.sub(r"\s+", " ", query).strip()


def _requested_traderie_variant(query: str) -> str:
    if re.search(r"\b(?:mfr|mega\s+neon\s+fly\s+ride)\b", query or "", re.I):
        return "mfr"
    if re.search(r"\b(?:nfr|neon\s+fly\s+ride)\b", query or "", re.I):
        return "nfr"
    return ""


def fmt_ago(ts) -> str:
    d = max(0, int(time.time()) - int(ts or 0))
    if d < 60:
        return "just now"
    if d < 3600:
        return f"{d // 60}m ago"
    if d < 86400:
        return f"{d // 3600}h ago"
    return f"{d // 86400}d ago"


def _traderie_variant_label(price: dict, variant_name: str = None) -> str:
    labels = []
    raw_key = str(price.get("raw_key") or "")
    for attribute, value in re.findall(r"(?:^|_)([A-Za-z][A-Za-z0-9_]*)=([^_]+)", raw_key):
        attribute_key = re.sub(r"[^a-z]", "", attribute.lower())
        if value.lower() == "true" and attribute_key in {"flying", "fly", "isflying", "isfly"}:
            labels.append("Fly")
        elif value.lower() == "true" and attribute_key in {"rideable", "ride", "isrideable"}:
            labels.append("Ride")
        elif value.lower() == "true" and attribute_key in {"neon", "isneon"}:
            labels.append("Neon")
        elif value.lower() == "true" and attribute_key in {"meganeon", "ismeganeon"}:
            labels.append("Mega Neon")
        else:
            labels.append(f"{attribute.replace('_', ' ').title()}: {value}")

    variant_id = price.get("variant_id")
    if variant_name and not any(label in {"Neon", "Mega Neon"} for label in labels):
        if variant_name in {"Neon", "Mega Neon"} and {"Fly", "Ride"}.issubset(labels):
            abbreviation = "NFR" if variant_name == "Neon" else "MFR"
            label = f"{variant_name} Fly Ride ({abbreviation})"
        elif variant_name == "Regular":
            label = " ".join(labels) if labels else "Regular"
        else:
            label = " ".join([variant_name] + labels)
        return f"{label} variant {variant_id}"[:80] if variant_id is not None else label[:80]

    if labels:
        label = " ".join(labels)
        return f"{label} variant {variant_id}"[:80] if variant_id is not None else label[:80]
    if variant_id is not None:
        return f"Variant {variant_id}"
    return "Base"


async def traderie_adoptme_variant_names() -> tuple:
    global _traderie_adoptme_variant_cache
    now = time.monotonic()
    if (
        _traderie_adoptme_variant_cache
        and now - _traderie_adoptme_variant_cache[0] < TRADERIE_ADOPTME_VARIANT_CACHE_TTL
    ):
        return _traderie_adoptme_variant_cache[1], "ok"

    url = "https://traderie.com/api/adopt_me/items/values?type=pets"
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; DealDeckBot/1.0)",
        "Accept": "application/json",
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                body = await resp.text()
                if resp.status != 200:
                    return {}, f"HTTP {resp.status} from Traderie Adopt Me variant data"
        payload = json.loads(body)
    except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as exc:
        return {}, f"Traderie Adopt Me variant request failed: {exc!r}"

    items = payload.get("prices") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return {}, "Traderie Adopt Me variant response did not contain item data"

    names_by_item = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = item.get("item_id") or item.get("id")
        variants = item.get("variants")
        if item_id is None or not isinstance(variants, list):
            continue
        names = {
            str(variant["id"]): str(variant["name"])
            for variant in variants
            if isinstance(variant, dict) and variant.get("id") is not None and variant.get("name")
        }
        if names:
            names_by_item[str(item_id)] = names
    if not names_by_item:
        return {}, "Traderie Adopt Me variant response contained no variant labels"

    _traderie_adoptme_variant_cache = (now, names_by_item)
    return names_by_item, "ok"


def _parse_traderie_records(
    data,
    max_records: int = 3,
    include_unpriced: bool = False,
    game: str = None,
    variant_names_by_item: dict = None,
) -> list:
    if isinstance(data, dict):
        for k in ("items", "data", "results", "listings"):
            if isinstance(data.get(k), list):
                data = data[k]
                break
        else:
            data = [data]
    out = []
    for it in data if isinstance(data, list) else []:
        if not isinstance(it, dict):
            continue
        name = it.get("name") or it.get("title") or it.get("item") or str(it.get("slug", "")).replace("-", " ").title()
        item_id = str(it.get("id") or it.get("item_id") or "")
        variant_names = (variant_names_by_item or {}).get(item_id, {}) if game == "adoptme" else {}
        values = []
        for price in it.get("prices", []) if isinstance(it.get("prices"), list) else []:
            if not isinstance(price, dict):
                continue
            value = price.get("user_value")
            value_type = "user value"
            if value in (None, "", 0):
                value = price.get("avg")
                value_type = "average"
            if value in (None, "", 0):
                continue
            try:
                numeric_value = float(value)
            except (TypeError, ValueError):
                continue
            if numeric_value <= 0:
                continue
            if numeric_value.is_integer():
                numeric_value = int(numeric_value)
            raw_key = str(price.get("raw_key") or "")
            variant_id = price.get("variant_id")
            values.append({
                "value": numeric_value,
                "type": value_type,
                "variant": _traderie_variant_label(
                    price,
                    variant_names.get(str(variant_id)) if variant_id is not None else None,
                ),
                "variant_id": variant_id,
                "variant_key": raw_key or (f"variant:{variant_id}" if variant_id is not None else "base"),
            })
        if name and not values:
            val = next((it[k] for k in _VALUE_KEYS if it.get(k) not in (None, "")), None)
            if val is not None:
                try:
                    numeric_value = float(val)
                except (TypeError, ValueError):
                    numeric_value = None
                if numeric_value is not None and numeric_value > 0:
                    if numeric_value.is_integer():
                        numeric_value = int(numeric_value)
                    values.append({
                        "value": numeric_value,
                        "type": "value",
                        "variant": "Base",
                        "variant_id": None,
                        "variant_key": "base",
                    })
        if name and (values or include_unpriced):
            out.append({
                "name": str(name)[:120],
                "values": values,
                "similarity": it.get("sim"),
                "image": str(it.get("img") or ""),
                "type": str(it.get("type") or ""),
                "slug": str(it.get("slug") or ""),
                "item_id": item_id,
            })
        if max_records is not None and len(out) >= max_records:
            break
    return out


def _format_traderie_records(records: list) -> list:
    formatted = []
    for item in records:
        display_values = _display_traderie_values(item, limit=12)
        options = [
            f"{value['variant']} — {value['type']} {value['value']}"
            for value in display_values
        ]
        if len(item["values"]) > len(display_values):
            options.append(f"{len(item['values']) - len(display_values)} more variants not shown")
        formatted.append(f"{item['name']}: " + "; ".join(options))
    return formatted


def _value_lookup_embed(records: list, query: str = ""):
    item = records[0]
    item_name = discord.utils.escape_markdown(discord.utils.escape_mentions(item["name"]))
    requested_variant = _requested_traderie_variant(query)
    if requested_variant:
        selected = _select_trade_variant(item, requested_variant)
    else:
        selected = _select_trade_variant(item, "regular") if item.get("type", "").lower() == "pets" else None
        if not selected:
            selected = _select_trade_variant(item)

    title = f"{requested_variant.upper()} {item_name}" if requested_variant else item_name
    description = (
        f"**Value:** `{_format_value_number(selected['value'])}`"
        if selected
        else (
            f"No value is listed for **{requested_variant.upper()}**."
            if requested_variant
            else "Add the item's variant to get an exact value."
        )
    )
    embed = discord.Embed(
        title=title[:256],
        description=description,
        color=0x5865F2,
    )
    image_url = _safe_embed_image_url(item.get("image", ""))
    if image_url:
        embed.set_thumbnail(url=image_url)
    return embed


def _value_error_embed(item_query: str, message: str):
    return discord.Embed(
        title=discord.utils.escape_markdown(discord.utils.escape_mentions(item_query[:120] or "Value lookup")),
        description=message,
        color=0x5865F2,
    )


async def _deliver_value_embed(interaction: discord.Interaction, embed: discord.Embed):
    try:
        await interaction.user.send(
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except discord.Forbidden as exc:
        print(f"[Value DM] User {interaction.user.id} has DMs disabled: {exc!r}")
        await interaction.edit_original_response(
            content=None,
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        return False
    except discord.HTTPException as exc:
        print(f"[Value DM] Failed to send a value embed to user {interaction.user.id}: {exc!r}")
        await interaction.edit_original_response(
            content=None,
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        return False

    try:
        await interaction.delete_original_response()
    except discord.HTTPException as exc:
        print(f"[Value DM] Couldn't remove the temporary response for {interaction.user.id}: {exc!r}")
    return True


def _display_traderie_values(item_record: dict, limit: int = 6) -> list:
    values = item_record.get("values", [])
    if item_record.get("type", "").lower() != "pets" or len(values) <= limit:
        return values[:limit]

    preferred_markers = ("(nfr)", "(mfr)", "fly ride variant", "neon variant", "mega neon variant")
    selected = []
    for marker in preferred_markers:
        match = next(
            (value for value in values if marker in value.get("variant", "").lower() and value not in selected),
            None,
        )
        if match:
            selected.append(match)
        if len(selected) >= limit:
            return selected
    for value in values:
        if value not in selected:
            selected.append(value)
        if len(selected) >= limit:
            break
    return selected


def _record_value_history(data: dict, game: str, query: str, item_records: list, timestamp: int = None):
    timestamp = int(timestamp or time.time())
    history = data.setdefault("value_history", [])
    cutoff = timestamp - VALUE_HISTORY_RETENTION_SECONDS
    history[:] = [row for row in history if int(row.get("ts", 0)) >= cutoff]
    latest = {}
    for row in reversed(history):
        key = (row.get("game"), row.get("query_key"), row.get("variant_key"))
        if key not in latest:
            latest[key] = row
    query_key = _normalize_game_text(query)
    for item in item_records[:1]:
        for value in item.get("values", []):
            row = {
                "game": game,
                "query": query[:100],
                "query_key": query_key,
                "item": item["name"],
                "variant": value["variant"],
                "variant_id": value.get("variant_id"),
                "variant_key": value["variant_key"],
                "value": value["value"],
                "value_type": value["type"],
                "source": "Traderie",
                "ts": timestamp,
            }
            key = (game, query_key, row["variant_key"])
            previous = latest.get(key)
            if previous and previous.get("value") == row["value"] and timestamp - int(previous.get("ts", 0)) < 86400:
                continue
            history.append(row)
            latest[key] = row
    if len(history) > VALUE_HISTORY_MAX_ENTRIES:
        del history[:-VALUE_HISTORY_MAX_ENTRIES]


def _value_snapshot_map(item_record: dict) -> dict:
    return {
        value["variant_key"]: {
            "value": value["value"],
            "variant": value["variant"],
            "variant_id": value.get("variant_id"),
        }
        for value in item_record.get("values", [])
    }


def _changed_value_lines(previous: dict, current: dict) -> list:
    changes = []
    for key, new_value in current.items():
        old_value = previous.get(key)
        if old_value is None:
            if previous:
                changes.append(f"{new_value['variant']} is now {_format_value_number(new_value['value'])}")
        elif old_value.get("value") != new_value.get("value"):
            changes.append(
                f"{new_value['variant']}: {_format_value_number(old_value['value'])} → "
                f"{_format_value_number(new_value['value'])}"
            )
    return changes


async def traderie_lookup_records(query: str, game: str = None) -> tuple:
    """Best-effort Traderie lookup. Returns (structured results, note, game slug)."""
    if not query:
        return None, "empty query", None
    search_query = _traderie_search_query(query)
    if not search_query:
        return None, "item name is required", None
    game_info = _resolve_traderie_game(game, query)
    game_slug = game_info[0] if isinstance(game_info, tuple) else game_info
    if not game_slug:
        return None, "select a game or configure TRADERIE_GAME", None
    q = urllib.parse.quote(search_query)
    if TRADERIE_SEARCH_URL:
        url = TRADERIE_SEARCH_URL.replace("{query}", q).replace("{game}", game_slug)
    else:
        url = f"https://traderie.com/api/{game_slug}/items?search={q}"
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; DealDeckBot/1.0)",
        "Accept": "application/json",
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                body = await resp.text()
                if resp.status != 200:
                    return None, f"HTTP {resp.status} from {url}", game_slug
        data = json.loads(body)
    except Exception as e:
        return None, f"{e!r} ({url})", game_slug

    variant_names = {}
    if game_slug == "adoptme":
        variant_names, variant_note = await traderie_adoptme_variant_names()
        if variant_note != "ok":
            print(f"[Traderie Adopt Me variants] {variant_note}")
    found = _parse_traderie_records(
        data,
        game=game_slug,
        variant_names_by_item=variant_names,
    )
    if not found:
        return None, f"Got a reply from {url} but could not find item values in it", game_slug
    return found, "ok", game_slug


async def traderie_catalog_page(game: str, page: int) -> tuple:
    """Fetch one public Traderie item-catalog page, including items without a listed value."""
    game_info = _resolve_traderie_game(game)
    game_slug = game_info[0] if isinstance(game_info, tuple) else game_info
    if not game_slug:
        return None, "select a supported game", None

    cache_key = (game_slug, max(0, page))
    cached = _traderie_catalog_cache.get(cache_key)
    now = time.monotonic()
    if cached and now - cached[0] < TRADERIE_CATALOG_CACHE_TTL:
        return cached[1], "ok", game_slug

    url = f"https://traderie.com/api/{urllib.parse.quote(game_slug, safe='')}/items?page={cache_key[1]}"
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; DealDeckBot/1.0)",
        "Accept": "application/json",
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                body = await resp.text()
                if resp.status != 200:
                    return None, f"HTTP {resp.status} from Traderie catalog", game_slug
        data = json.loads(body)
    except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as exc:
        return None, f"Traderie catalog request failed: {exc!r}", game_slug

    variant_names = {}
    if game_slug == "adoptme":
        variant_names, variant_note = await traderie_adoptme_variant_names()
        if variant_note != "ok":
            print(f"[Traderie Adopt Me variants] {variant_note}")
    records = _parse_traderie_records(
        data,
        max_records=None,
        include_unpriced=True,
        game=game_slug,
        variant_names_by_item=variant_names,
    )
    if len(_traderie_catalog_cache) >= 100:
        oldest_key = min(_traderie_catalog_cache, key=lambda key: _traderie_catalog_cache[key][0])
        _traderie_catalog_cache.pop(oldest_key, None)
    _traderie_catalog_cache[cache_key] = (now, records)
    return records, "ok", game_slug


async def traderie_catalog_all(game: str) -> tuple:
    """Fetch every page of a game's catalog, stopping on empty or partial pages."""
    records = []
    seen_pages = set()
    game_slug = game
    for page in range(TRADERIE_CATALOG_MAX_PAGES):
        page_records, note, resolved_game = await traderie_catalog_page(game_slug, page)
        if page_records is None:
            return None, note, resolved_game or game_slug
        game_slug = resolved_game or game_slug
        if not page_records:
            break
        signature = tuple(
            str(item.get("item_id") or item.get("slug") or item.get("name") or "")
            for item in page_records
        )
        if signature in seen_pages:
            return None, "Traderie repeated a catalog page; stopped to avoid duplicate posts.", game_slug
        seen_pages.add(signature)
        records.extend(page_records)
        if len(page_records) < TRADERIE_CATALOG_PAGE_SIZE:
            break
    else:
        return None, f"Catalog exceeds the {TRADERIE_CATALOG_MAX_PAGES}-page safety limit.", game_slug
    return records, "ok", game_slug


async def traderie_lookup(query: str, game: str = None) -> tuple:
    """Best-effort Traderie lookup. Returns (formatted values or None, debug note)."""
    records, note, game_slug = await traderie_lookup_records(query, game)
    if not records:
        return None, note
    data = load_data()
    _record_value_history(data, game_slug, query, records)
    save_data(data)
    return "\n".join(_format_traderie_records(records)), "ok"


def local_value_context(query: str) -> str:
    """Values from the server itself: analyst /post_value alerts, open orders and recent verified trades."""
    words = [w for w in re.findall(r"[a-z0-9']+", (query or "").lower()) if len(w) >= 3]
    if not words:
        return ""
    data = load_data()
    lines = []
    for v in reversed(data.get("values", [])):
        blob = f"{v.get('item', '')} {v.get('category', '')}".lower()
        if any(w in blob for w in words):
            lines.append(
                f"Analyst alert: {v.get('item')} ({v.get('category')}) — {v.get('trend')}, rate {v.get('rate')}, "
                f"note: {v.get('note')} (by {v.get('by')}, {fmt_ago(v.get('ts'))})"
            )
        if len(lines) >= 3:
            break
    n_orders = 0
    for o in data.get("orders", {}).values():
        blob = f"{o.get('offering', '')} {o.get('looking_for', '')}".lower()
        if any(w in blob for w in words):
            lines.append(f"Open order: {o.get('tag')} offering '{o.get('offering')}' for '{o.get('looking_for')}'")
            n_orders += 1
            if n_orders >= 3:
                break
    n_trades = 0
    for v in data.get("vouches", []):
        if any(w in str(v.get("summary", "")).lower() for w in words):
            lines.append(f"Recent verified trade: {v.get('summary')} ({fmt_ago(v.get('ts'))})")
            n_trades += 1
            if n_trades >= 3:
                break
    return "\n".join(lines)


async def build_value_context(question: str, game: str = None) -> str:
    if not is_value_question(question):
        return "The user's question is not about an item value."
    game_info = _resolve_traderie_game(game, question)
    detected_game = _detect_traderie_game(question)
    query_text = question
    if isinstance(game_info, tuple) and detected_game and detected_game[0] == game_info[0]:
        query_text = re.sub(
            rf"(?<!\w){re.escape(detected_game[2])}(?!\w)",
            " ",
            query_text,
            flags=re.I,
        )
    query = extract_item_query(query_text)
    parts = [f"Item the user asked about: {query or 'not clear'}"]
    if game and game.lower() == "other":
        parts.append(
            "The user selected another game. Do not query or guess a Traderie game; use matching server value data only."
        )
        text, _ = None, "other game selected"
    elif isinstance(game_info, tuple):
        game_slug, game_label = game_info[:2]
        parts.append(f"Selected game: {game_label}. Traderie source: https://traderie.com/{game_slug}")
        text, _ = await traderie_lookup(query, game_slug)
    elif game_info:
        parts.append(f"Selected Traderie game: {game_info}. Use only its returned data.")
        text, _ = await traderie_lookup(query, game_info)
    else:
        parts.append(
            "The game is not clear. Do not guess a game's value; ask which game or use matching server value data."
        )
        text, _ = None, "game not specified"
    if text:
        parts.append("Traderie item values:\n" + text)
    else:
        parts.append("No live Traderie item value was found (do not mention technical errors).")
    local = local_value_context(query)
    parts.append("Server value data:\n" + local if local else "No matching server value alerts, orders or trades.")
    return "\n".join(parts)


def _parse_trade_items(side: str) -> list:
    items = []
    for raw_item in re.split(r"[\n,;+]+", side):
        raw_item = raw_item.strip().strip("`•*- ")
        if not raw_item:
            continue
        quantity_match = re.match(r"^(\d+)\s*[x×]\s*(.+)$", raw_item, re.I)
        quantity = int(quantity_match.group(1)) if quantity_match else 1
        name = quantity_match.group(2).strip() if quantity_match else raw_item
        variant_match = re.search(
            r"\[((?:(?:mega\s+)?neon\s+fly\s+ride(?:\s*\((?:nfr|mfr)\))?|nfr|mfr|"
            r"fly\s+ride|ride\s+fly|fly|ride)(?:\s+variant\s+\d+)?|variant\s+\d+|base)\]\s*$",
            name,
            re.I,
        )
        variant = _normalize_game_text(variant_match.group(1)) if variant_match else None
        query = name[:variant_match.start()].strip() if variant_match else name
        if query and 1 <= quantity <= 99:
            items.append({"name": query[:80], "quantity": quantity, "variant": variant})
    return items


def parse_trade_comparison(text: str):
    give_match = re.search(
        r"(?:\bi\s+)?give\s*:\s*(.+?)(?=\s*(?:i\s+)?(?:get|receive|receiving)\s*:)",
        text or "",
        re.I | re.S,
    )
    get_match = re.search(
        r"(?:\bi\s+)?(?:get|receive|receiving)\s*:\s*(.+)$",
        text or "",
        re.I | re.S,
    )
    if not give_match or not get_match:
        return None
    give_items = _parse_trade_items(give_match.group(1).strip(" ;|\n"))
    get_items = _parse_trade_items(get_match.group(1).strip(" ;|\n"))
    if not give_items or not get_items:
        return None
    return {"give": give_items, "get": get_items}


def is_trade_comparison_request(text: str) -> bool:
    if parse_trade_comparison(text):
        return True
    return bool(re.search(
        r"\b(compare trade|trade comparison|fair trade|w\s*/?\s*f\s*/?\s*l)\b",
        text or "",
        re.I,
    ))


def _format_value_number(value) -> str:
    number = float(value)
    if number.is_integer():
        return f"{int(number):,}"
    return f"{number:,.2f}".rstrip("0").rstrip(".")


def _select_trade_variant(item_record: dict, requested_variant: str = None):
    values = item_record.get("values", [])
    if requested_variant:
        requested = _normalize_game_text(requested_variant)
        abbreviation_match = re.fullmatch(r"(nfr|mfr)(?:\s+variant\s+(\d+))?", requested)
        if abbreviation_match and abbreviation_match.group(2):
            abbreviation = abbreviation_match.group(1)
            variant_id = abbreviation_match.group(2)
            full_label = "neon fly ride" if abbreviation == "nfr" else "mega neon fly ride"
            matches = [
                value for value in values
                if str(value.get("variant_id")) == variant_id
                and _normalize_game_text(value.get("variant", "")).startswith(full_label)
            ]
        elif requested.startswith("variant "):
            variant_id = requested.removeprefix("variant ").strip()
            matches = [value for value in values if str(value.get("variant_id")) == variant_id]
        else:
            abbreviations = {
                "nfr": "neon fly ride",
                "mfr": "mega neon fly ride",
                "ride fly": "fly ride",
            }
            if requested in abbreviations:
                requested = abbreviations[requested]
            else:
                requested = re.sub(r"\b(?:nfr|mfr)\b", "", requested).strip()
            requested = _normalize_game_text(requested)
            matches = []
            for value in values:
                variant_label = _normalize_game_text(re.sub(
                    r"\b(?:nfr|mfr)\b",
                    "",
                    _normalize_game_text(value.get("variant", "")),
                ))
                if variant_label == requested or variant_label.startswith(requested + " variant "):
                    matches.append(value)
        return matches[0] if len(matches) == 1 else None
    distinct_values = {value["value"] for value in values}
    return values[0] if len(distinct_values) == 1 and values else None


def _trade_variant_options(item_record: dict) -> str:
    selected = _display_traderie_values(item_record, limit=6)
    options = [
        f"{value['variant']} ({_format_value_number(value['value'])})"
        for value in selected
    ]
    if len(item_record.get("values", [])) > len(selected):
        options.append(f"{len(item_record.get('values', [])) - len(selected)} more variants")
    return ", ".join(options)


async def compare_trade_values(question: str) -> str:
    parsed = parse_trade_comparison(question)
    game_info = _resolve_traderie_game(text=question)
    if not game_info:
        return (
            "I need the game and both sides to compare values. Use this format:\n"
            "```text\nGame: MM2\nGive: Item A, Item B\nGet: Item C\n```"
        )
    game_slug = game_info[0] if isinstance(game_info, tuple) else game_info
    game_label = game_info[1] if isinstance(game_info, tuple) else game_info
    source_url = f"https://traderie.com/{game_slug}"
    if not parsed:
        return (
            f"To compare a {game_label} trade, send both sides like this:\n"
            f"```text\nGame: {game_label}\nGive: Item A, Item B\nGet: Item C\n```"
        )
    if len(parsed["give"]) > 6 or len(parsed["get"]) > 6:
        return "Please compare no more than six items on each side at a time."

    lookup_cache = {}
    history_records = {}
    selections = {"give": [], "get": []}
    needs_variant = []
    missing_items = []
    timestamp = int(time.time())
    for side, items in parsed.items():
        for trade_item in items:
            query = trade_item["name"]
            if query not in lookup_cache:
                records, _, resolved_slug = await traderie_lookup_records(query, game_slug)
                lookup_cache[query] = records
                if records:
                    history_records[query] = (resolved_slug, records)
            records = lookup_cache[query]
            if not records:
                missing_items.append(query)
                continue
            item_record = records[0]
            selected = _select_trade_variant(item_record, trade_item["variant"])
            if not selected:
                if len(needs_variant) < 4:
                    needs_variant.append(f"{query}: {_trade_variant_options(item_record)}")
                continue
            selections[side].append({
                "name": item_record["name"],
                "quantity": trade_item["quantity"],
                "variant": selected["variant"],
                "value": selected["value"],
            })
    if history_records:
        data = load_data()
        for query, (resolved_slug, records) in history_records.items():
            _record_value_history(data, resolved_slug, query, records, timestamp)
        save_data(data)
    if missing_items:
        missing = ", ".join(f"`{name}`" for name in dict.fromkeys(missing_items))
        return f"I couldn't find a current Traderie value for {missing}; I didn't estimate it. Try exact item names. <{source_url}>"
    if needs_variant:
        return (
            "I found multiple value variants, so I won't guess which one you mean:\n"
            + "\n".join(f"• {entry}" for entry in needs_variant)
            + f"\n\nResend the trade with the full variant label in brackets, e.g. `Shadow Dragon [Fly Ride variant 123]`. <{source_url}>"
        )[:1900]

    totals = {
        side: sum(item["quantity"] * float(item["value"]) for item in selections[side])
        for side in ("give", "get")
    }

    def format_side(items: list) -> str:
        return "\n".join(
            f"• {item['quantity']}× {item['name'][:55]} [{item['variant'][:30]}]: "
            f"{_format_value_number(item['value'])} each"
            for item in items
        )

    difference = totals["get"] - totals["give"]
    if difference > 0:
        diff_text = f"You receive {_format_value_number(difference)} more by listed value."
    elif difference < 0:
        diff_text = f"You give {_format_value_number(abs(difference))} more by listed value."
    else:
        diff_text = "The listed values are equal."
    return (
        f"**Traderie comparison — {game_label}**\n"
        f"**You give:**\n{format_side(selections['give'])}\n"
        f"**Total:** `{_format_value_number(totals['give'])}`\n\n"
        f"**You get:**\n{format_side(selections['get'])}\n"
        f"**Total:** `{_format_value_number(totals['get'])}`\n\n"
        f"**Difference:** {diff_text}\n"
        f"Values checked <t:{timestamp}:R> • Source: Traderie <{source_url}>\n"
        "Listed values don't guarantee a fair or safe trade. Before confirming, verify every item and variant in-game, "
        "check the other trader's account, and don't trust screenshots or off-platform links."
    )[:1900]


async def groq_answer(question: str, guild=None, game: str = None) -> str:
    if is_trade_comparison_request(question):
        return await compare_trade_values(question)
    if not groq_ready():
        return "AI is not configured right now. Please ask a staff member."
    value_request = is_value_question(question)
    value_context = await build_value_context(question, game) if value_request else ""
    system_prompt = (
        "You are the DealDeck server helper bot. Answer exactly what the user asked, directly and helpfully. "
        "Use the server information and live data below first; for general trading questions use your own knowledge. "
        "Keep answers short (max 6 sentences). Never reply with 'I don't know' or 'please ask staff' — "
        "always give a useful answer or your best guidance. "
        + (
            "Only discuss item values, prices, or Traderie when the user asks about them. "
            "Use the VALUE DATA section: quote provided Traderie or server values and identify the source. "
            "When several variants are listed, show the available variant labels and values; never silently pick one. "
            "Never invent exact prices. If the game is unclear, ask which game instead of guessing. "
            "If no live value was found, say so briefly and direct the user to the linked Traderie page or server value board. "
            if value_request else
            "Do not volunteer item values, prices, or Traderie links unless the user asks about them. "
        )
        +
        "Reply in the same language the user wrote in (English, Tagalog or Bisaya).\n\n"
        "Use the LIVE SERVER DATA for questions about the owner, staff, team, middlemen, roles, channels and stats. "
        "Never share bot tokens or API keys.\n\n"
        "SERVER INFORMATION:\n" + SERVER_KNOWLEDGE +
        "\nLIVE SERVER DATA:\n" + build_live_server_info(guild) +
        ("\n\nVALUE DATA:\n" + value_context if value_request else "")
    )
    answer, err = await groq_chat(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": question[:700]}],
        max_tokens=800, temperature=0.2, timeout=20,
    )
    if answer:
        answer = answer[:1800]
        game_info = _resolve_traderie_game(game, question) if value_request else None
        source_game = game_info[0] if isinstance(game_info, tuple) else game_info
        source_url = f"https://traderie.com/{source_game}" if source_game else None
        if source_url and source_url not in answer:
            source_note = f"\n\nTraderie: <{source_url}>"
            answer = answer[:1800 - len(source_note)].rstrip() + source_note
        return answer
    if err and ("HTTP 401" in err or "HTTP 403" in err):
        return "AI is not set up correctly right now (API key problem). Please tell a staff member."
    return "I'm busy right now, please try again in a moment or ask staff."


# ===================== TICKET CREATION CORE =====================
async def open_mm_ticket_room(
    guild: discord.Guild,
    opener: discord.Member,
    partner_raw: str,
    your_offer: str,
    their_offer: str,
    notes: str = "None",
    partner_member_override=None,
) -> discord.TextChannel:
    t_num, has_fast_pass = reserve_ticket(opener.id, use_fast_pass=True)

    cat = await get_ticket_category(guild)
    mm_role = discord.utils.get(guild.roles, name=MM_ROLE_NAME)

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        opener: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True),
        guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
    }
    if mm_role:
        overwrites[mm_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True)

    partner_member = partner_member_override or await resolve_member(guild, partner_raw)
    if partner_member and partner_member.id == opener.id:
        partner_member = None
    if partner_member:
        overwrites[partner_member] = discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True)

    clean_name = re.sub(r"[^a-z0-9]", "", opener.name.lower())[:10] or "trader"
    prefix = "⚡・vip-mm" if has_fast_pass else "🎫・mm"
    ticket_ch = await guild.create_text_channel(
        name=f"{prefix}-{t_num:03d}-{clean_name}",
        category=cat,
        overwrites=overwrites,
        topic=f"MM Ticket #{t_num:03d} | Opener: {opener.id}",
    )

    register_ticket(ticket_ch.id, {
        "num": t_num, "type": "Middleman", "opener_id": opener.id,
        "partner_id": partner_member.id if partner_member else None,
        "your_offer": your_offer, "their_offer": their_offer,
        "claimed_by": None, "signed_by": [], "locked": False, "completed": False,
    })

    scammers = load_data().get("scammers", {})
    warnings = []
    if (discord.utils.utcnow() - opener.created_at).days < 7:
        warnings.append(f"⚠️ **New Account Warning:** {opener.mention} account is under 7 days old!")
    if str(opener.id) in scammers:
        warnings.append(f"🚨 **SCAMMER FLAG:** {opener.mention} is on the flagged list!")
    if partner_member:
        if (discord.utils.utcnow() - partner_member.created_at).days < 7:
            warnings.append(f"⚠️ **New Account Warning:** {partner_member.mention} account is under 7 days old!")
        if str(partner_member.id) in scammers:
            warnings.append(f"🚨 **SCAMMER FLAG:** {partner_member.mention} is on the flagged list!")

    status_str = "⚡ PRIORITY TICKET — Waiting for MM" if has_fast_pass else "🟡 Waiting for Verified Middleman"
    ticket_view = TicketControlView(
        ticket_num=t_num, ticket_type="⚖️ MIDDLEMAN TRADE", opener_mention=opener.mention,
        opener_avatar=opener.display_avatar.url,
        details=(
            f"### 📦 Trade Details\n"
            f"▸ **Partner:** {partner_member.mention if partner_member else discord.utils.escape_markdown(partner_raw)}\n"
            f"▸ **Opener Giving:** `{your_offer}`\n"
            f"▸ **Partner Giving:** `{their_offer}`\n"
            f"▸ **Notes:** {notes}"
        ),
        status=status_str, accent=0xFFD166,
    )

    ping_text = f"{opener.mention}"
    if mm_role:
        ping_text += f" | {mm_role.mention}"
    if partner_member:
        ping_text += f" | {partner_member.mention}"

    await ticket_ch.send(content=ping_text)
    await ticket_ch.send(view=ticket_view)

    if warnings:
        warn_card = ui.LayoutView(timeout=None)
        warn_card.add_item(ui.Container(ui.TextDisplay("## ⚠️ ━━〔 RISK SCANNER ALERT 〕━━ ⚠️\n" + "\n".join(warnings)), accent_colour=0xEF476F))
        await ticket_ch.send(view=warn_card)

    await ticket_ch.send(view=ContractView(your_offer=your_offer, their_offer=their_offer))
    return ticket_ch


async def handle_accept_order(interaction: discord.Interaction):
    data = load_data()
    msg_id = interaction.message.id if interaction.message else None
    oid, order = None, None
    for k, o in data.get("orders", {}).items():
        if o.get("message_id") == msg_id:
            oid, order = k, o
            break
    if not order:
        return await interaction.response.send_message("❌ This order is no longer active.", ephemeral=True)
    if order["poster_id"] == interaction.user.id:
        return await interaction.response.send_message("❌ You cannot accept your own order!", ephemeral=True)

    await interaction.response.defer(ephemeral=True)

    data["orders"].pop(oid, None)
    save_data(data)
    web_cache_invalidate()

    guild = interaction.guild
    poster = guild.get_member(order["poster_id"])
    if not poster:
        try:
            poster = await guild.fetch_member(order["poster_id"])
        except Exception:
            poster = None
    ch = await open_mm_ticket_room(
        guild=guild, opener=interaction.user, partner_raw=str(order["poster_id"]),
        your_offer=order["looking_for"], their_offer=order["offering"],
        notes=f"Accepted Order #{oid}", partner_member_override=poster,
    )
    await interaction.followup.send(f"🤝 Accepted Order #{oid}! Ticket opened: {ch.mention}", ephemeral=True)


def web_cache_invalidate():
    try:
        bot._web_cache = {"ts": 0, "payload": None}
    except NameError:
        pass


# ===================== MODALS =====================
class MiddlemanRequestModal(ui.Modal, title="⚖️ Request a Verified Middleman"):
    partner = ui.TextInput(label="Partner's Discord Username or User ID", placeholder="e.g. alex or 123456789012345678", max_length=100)
    your_offer = ui.TextInput(label="Your Items & Details", placeholder="Describe what you are trading...", max_length=200)
    their_offer = ui.TextInput(label="Partner's Items & Details", placeholder="Describe what your partner is trading...", max_length=200)
    notes = ui.TextInput(label="Extra Notes (Optional)", style=discord.TextStyle.paragraph, max_length=400, required=False)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        ch = await open_mm_ticket_room(
            interaction.guild, interaction.user, self.partner.value,
            self.your_offer.value, self.their_offer.value, self.notes.value or "None",
        )
        await interaction.followup.send(f"✅ Your Middleman ticket is open: {ch.mention}", ephemeral=True)


class InsuranceClaimModal(ui.Modal, title="🛡️ File Insurance Claim / Dispute"):
    ticket_ref = ui.TextInput(label="Ticket ID or Number", placeholder="e.g. #014 or mm-014", max_length=50)
    what_happened = ui.TextInput(label="Explain What Happened", style=discord.TextStyle.paragraph, max_length=600)
    proof_link = ui.TextInput(label="Video / Screenshot Proof Link (Optional)", max_length=300, required=False)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild, user = interaction.guild, interaction.user
        t_num, _ = reserve_ticket(user.id)

        cat = await get_ticket_category(guild)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        mm_role = discord.utils.get(guild.roles, name=MM_ROLE_NAME)
        if mm_role:
            overwrites[mm_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True)
        clean_name = re.sub(r"[^a-z0-9]", "", user.name.lower())[:10] or "user"
        ch = await guild.create_text_channel(name=f"🛡️・claim-{t_num:03d}-{clean_name}", category=cat, overwrites=overwrites)
        register_ticket(ch.id, {"num": t_num, "type": "Insurance Claim", "opener_id": user.id, "partner_id": None, "claimed_by": None})

        tv = TicketControlView(
            ticket_num=t_num, ticket_type="🛡️ INSURANCE CLAIM", opener_mention=user.mention, opener_avatar=user.display_avatar.url,
            details=f"### 📋 Claim Summary\n▸ **Ticket Ref:** `{self.ticket_ref.value}`\n▸ **Issue:** {self.what_happened.value}\n▸ **Proof:** {self.proof_link.value or 'Upload below'}",
            status="🔴 Pending Admin Audit", accent=0xEF476F,
        )
        await ch.send(content=f"{user.mention} — Upload your full screenshot/video proof below.")
        await ch.send(view=tv)
        await interaction.followup.send(f"🛡️ Insurance Claim opened: {ch.mention}", ephemeral=True)


class ReportServerModal(ui.Modal, title="🚨 Report a Discord Server"):
    invite = ui.TextInput(label="Server invite link", placeholder="discord.gg/example", max_length=200)
    reason = ui.TextInput(label="Why are you reporting it?", style=discord.TextStyle.paragraph, max_length=600)

    def __init__(self, invite_code: str = ""):
        super().__init__()
        if invite_code:
            self.invite.default = f"https://discord.gg/{invite_code}"

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return await interaction.response.send_message("Use this report panel inside a server.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            metadata = await fetch_server_invite_metadata(self.invite.value)
        except ValueError as exc:
            return await interaction.followup.send(f"❌ {exc}", ephemeral=True)
        except discord.HTTPException as exc:
            print(f"[Server Report] Invite lookup failed: {exc!r}")
            return await interaction.followup.send("❌ I couldn't look up that invite. Check that it is valid and try again.", ephemeral=True)
        try:
            result = await submit_server_report(interaction, "server", self.reason.value, metadata=metadata)
        except discord.HTTPException as exc:
            print(f"[Server Report] Could not post report: {exc!r}")
            return await interaction.followup.send("❌ I couldn't send the report to the staff review channel.", ephemeral=True)
        await interaction.followup.send(result, ephemeral=True)


class ReportUserModal(ui.Modal, title="🚨 Report a Discord User"):
    user_id = ui.TextInput(label="User ID", placeholder="Enable Developer Mode to copy their ID", max_length=22)
    reason = ui.TextInput(label="Why are you reporting them?", style=discord.TextStyle.paragraph, max_length=600)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return await interaction.response.send_message("Use this report panel inside a server.", ephemeral=True)
        clean_id = re.sub(r"\D", "", self.user_id.value)
        if not 17 <= len(clean_id) <= 20:
            return await interaction.response.send_message("❌ Enter a valid Discord user ID.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            result = await submit_server_report(
                interaction, "user", self.reason.value, target_user_id=int(clean_id)
            )
        except discord.HTTPException as exc:
            print(f"[User Report] Could not post report: {exc!r}")
            return await interaction.followup.send("❌ I couldn't send the report to the staff review channel.", ephemeral=True)
        await interaction.followup.send(result, ephemeral=True)


async def submit_server_report(interaction: discord.Interaction, report_type: str, reason: str,
                               metadata: dict = None, target_user_id: int = None) -> str:
    guild = interaction.guild
    log_ch = get_mod_log_channel(guild)
    if not log_ch:
        return "❌ No staff review channel was found. Please contact a moderator."

    data = load_data()
    reports = data.setdefault("server_reports", {})
    report_id = uuid.uuid4().hex
    created_at = int(time.time())
    report = {
        "type": report_type,
        "status": "pending",
        "reporter_id": interaction.user.id,
        "guild_id": guild.id,
        "reason": reason.strip()[:600],
        "created_at": created_at,
    }

    if report_type == "server":
        server_id = str(metadata["id"])
        report["server_id"] = int(metadata["id"])
        report["metadata"] = metadata
        registry = data.setdefault("server_registry", {})
        if server_id not in registry:
            registry[server_id] = {"status": "pending", "metadata": metadata}
        pending_count = sum(
            1 for item in reports.values()
            if item.get("type") == "server"
            and str(item.get("server_id")) == server_id
            and item.get("status") == "pending"
        ) + 1
        reporter_ids = [
            item.get("reporter_id") for item in reports.values()
            if item.get("type") == "server"
            and str(item.get("server_id")) == server_id
            and item.get("status") == "pending"
            and item.get("reporter_id")
        ]
        reporter_ids.append(interaction.user.id)
        embed = build_server_status_embed(metadata, registry.get(server_id), pending_count, reporter_ids)
        embed.title = f"Server report: {discord.utils.escape_markdown(discord.utils.escape_mentions(metadata['name']))}"
        embed.add_field(name="Reporter", value=f"<@{interaction.user.id}> (`{interaction.user.id}`)", inline=False)
        embed.add_field(name="Report reason", value=discord.utils.escape_mentions(reason.strip()[:600]), inline=False)
        view = ServerReportReviewView(report_id, report_type)
    else:
        report["target_user_id"] = target_user_id
        embed = discord.Embed(
            title="User report pending review",
            description=(
                f"**Reported user:** <@{target_user_id}> (`{target_user_id}`)\n"
                f"**Reporter:** <@{interaction.user.id}> (`{interaction.user.id}`)\n"
                f"**Reason:** {discord.utils.escape_mentions(reason.strip()[:600])}"
            ),
            color=0xFFD166,
            timestamp=datetime.datetime.now(datetime.timezone.utc),
        )
        view = ServerReportReviewView(report_id, report_type)

    message = await log_ch.send(embed=embed, view=view)
    report["log_message_id"] = message.id
    reports[report_id] = report
    save_data(data)
    return "✅ Your report was sent privately to staff for review. Thank you."


class CompleteVouchModal(ui.Modal, title="✅ Complete Trade & Award Trust Score"):
    partner_id_input = ui.TextInput(label="2nd Trader User ID (optional if known)", max_length=40, required=False)
    summary = ui.TextInput(label="Verified Trade Summary", placeholder="e.g. Collectible Bundle ⇄ Limited Asset", max_length=200)
    points = ui.TextInput(label="Base Trust Points (10 - 100)", default="25", max_length=5)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild, ch = interaction.guild, interaction.channel
        data = load_data()
        t_info = data["tickets"].get(str(ch.id), {})

        if t_info.get("completed"):
            return await interaction.followup.send("⚠️ This trade was already completed and rewarded.", ephemeral=True)

        opener_id, partner_id = t_info.get("opener_id"), t_info.get("partner_id")

        digits = re.sub(r"\D", "", self.partner_id_input.value or "")
        if len(digits) >= 17:
            partner_id = int(digits)

        try:
            base_pts = max(10, min(100, int(self.points.value)))
        except ValueError:
            base_pts = 25

        is_happy = data.get("settings", {}).get("happy_hour", False)
        pts = base_pts * 2 if is_happy else base_pts
        coins_reward = 50 * 2 if is_happy else 50

        awarded, promo_checks, seen = [], [], set()
        for uid in [opener_id, partner_id]:
            if uid and uid not in seen:
                seen.add(uid)
                rec = get_user_record(data, str(uid))
                rec["trades"] += 1
                rec["mm_trades"] += 1
                rec["points"] += pts
                rec["coins"] += coins_reward
                rec["streak"] += 1
                awarded.append(f"<@{uid}> (`🔥 {rec['streak']} streak`)")
                promo_checks.append((uid, rec["points"]))

        if str(ch.id) in data["tickets"]:
            data["tickets"][str(ch.id)]["completed"] = True
        data["vouches"].insert(0, {"summary": self.summary.value, "mm": interaction.user.display_name, "pts": pts, "ts": int(time.time())})
        data["vouches"] = data["vouches"][:20]
        save_data(data)
        web_cache_invalidate()

        for uid, total_pts in promo_checks:
            await check_and_promote_member(guild, uid, total_pts)

        vouch_ch = find_channel_by_keyword(guild, "vouch")
        if isinstance(vouch_ch, discord.TextChannel):
            vc = ui.LayoutView(timeout=None)
            vc.add_item(
                ui.Container(
                    ui.Section(
                        ui.TextDisplay("## ✅ ━━〔 VERIFIED MIDDLEMAN VOUCH 〕━━ ✅\n-# Official completed trade logged by **◈・DealDeck**"),
                        accessory=ui.Thumbnail(interaction.user.display_avatar.url),
                    ),
                    ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                    ui.TextDisplay(
                        f"▸ **Traders:** {' ⇄ '.join(awarded) if awarded else 'Verified Traders'}\n"
                        f"▸ **Trade:** `{self.summary.value}`\n"
                        f"▸ **Verified MM:** {interaction.user.mention}\n"
                        f"▸ **Rewards:** `+{pts} Trust Pts` & `+{coins_reward} Deck Coins`"
                        + (" `⚡ 2X HAPPY HOUR!`" if is_happy else "")
                    ),
                    accent_colour=0x06D6A0,
                )
            )
            try:
                await vouch_ch.send(view=vc)
            except Exception:
                pass

        done_card = ui.LayoutView(timeout=None)
        done_card.add_item(
            ui.Container(
                ui.TextDisplay(f"## 🎉 ━━〔 TRADE COMPLETED 〕━━ 🎉\n▸ **Summary:** `{self.summary.value}`\n▸ **Awarded:** `+{pts} Trust Pts` & `+{coins_reward} Coins`\n-# Click **🔒 Close & Transcript** when ready!"),
                accent_colour=0x06D6A0,
            )
        )
        await ch.send(view=done_card)
        await interaction.followup.send("✅ Trade logged, Trust & Coins awarded, and Vouch posted!", ephemeral=True)


class PostOrderModal(ui.Modal, title="📋 Create New Order Book Listing"):
    order_type = ui.TextInput(label="Order Type (BUYING or SELLING)", default="BUYING", max_length=15)
    offering = ui.TextInput(label="What You Are Offering", placeholder="Describe your offer clearly...", max_length=200)
    looking_for = ui.TextInput(label="What You Are Looking For", placeholder="Describe what you want...", max_length=200)
    notes = ui.TextInput(label="Extra Notes (Optional)", max_length=300, required=False)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild, user = interaction.guild, interaction.user
        is_sell = "sell" in self.order_type.value.lower()
        kind_label = "🔵 SELLING" if is_sell else "🟢 BUYING"
        accent = 0x4CC9F0 if is_sell else 0x06D6A0

        data = load_data()
        data["order_counter"] += 1
        o_num = data["order_counter"]
        save_data(data)

        target = find_channel_by_keyword(guild, "order-book") or interaction.channel
        order_view = OrderCardView(
            order_id=o_num, poster_mention=user.mention, poster_avatar=user.display_avatar.url,
            kind_label=kind_label, offering=self.offering.value, looking_for=self.looking_for.value,
            notes=self.notes.value or "Open to fair offers", accent=accent,
        )

        try:
            if isinstance(target, discord.ForumChannel):
                res = await target.create_thread(
                    name=f"[{'SELLING' if is_sell else 'BUYING'}] #{o_num:03d} — {self.offering.value[:45]}",
                    view=order_view,
                )
                post_link = res.thread.jump_url
                message_id = res.message.id
            else:
                msg = await target.send(view=order_view)
                post_link = msg.jump_url
                message_id = msg.id
        except discord.HTTPException as e:
            return await interaction.followup.send(f"❌ Could not post the order: {e}", ephemeral=True)

        data = load_data()
        data["orders"][str(o_num)] = {
            "id": o_num, "poster_id": user.id, "message_id": message_id,
            "type": "sell" if is_sell else "buy", "tag": kind_label,
            "title": f"{'Selling' if is_sell else 'Buying'}: {self.offering.value[:55]}",
            "desc": f"Looking for: {self.looking_for.value[:90]} • By {user.display_name}",
            "offering": self.offering.value, "looking_for": self.looking_for.value, "ts": int(time.time()),
        }
        save_data(data)
        web_cache_invalidate()

        combined_text = f"{self.offering.value} {self.looking_for.value} {self.notes.value}".lower()
        for watch_uid, keywords in data.get("watches", {}).items():
            if int(watch_uid) == user.id:
                continue
            for kw in keywords:
                if kw.lower() in combined_text:
                    try:
                        watcher = guild.get_member(int(watch_uid)) or await guild.fetch_member(int(watch_uid))
                        if watcher:
                            await watcher.send(f"🔔 **DealDeck Snipe Alert!** Keyword **`{kw}`** matched:\n▸ {kind_label} `{self.offering.value}` ⇄ `{self.looking_for.value}`\n▸ Link: {post_link}")
                    except Exception:
                        pass
                    break

        await interaction.followup.send(f"✅ Order #{o_num:03d} posted: {post_link}", ephemeral=True)


# ===================== PERSISTENT VIEWS =====================
class ContractView(ui.LayoutView):
    def __init__(self, your_offer: str = "Offer A", their_offer: str = "Offer B", signed_text: str = "Waiting for both traders to sign..."):
        super().__init__(timeout=None)
        btn_sign = ui.Button(label="Sign & Lock Contract", emoji="✍️", style=discord.ButtonStyle.primary, custom_id="dealdeck:contract:sign")
        btn_sign.callback = self.on_sign
        self.add_item(
            ui.Container(
                ui.TextDisplay(f"### ✍️ ━━〔 DIGITAL TRADE CONTRACT 〕━━ ✍️\n▸ **Side A:** `{your_offer}`\n▸ **Side B:** `{their_offer}`\n▸ **Signatures:** {signed_text}"),
                ui.ActionRow(btn_sign),
                accent_colour=0x9D4EDD,
            )
        )

    async def on_sign(self, interaction: discord.Interaction):
        data = load_data()
        t_info = data["tickets"].get(str(interaction.channel.id))
        if not t_info:
            return await interaction.response.send_message("❌ Ticket record not found.", ephemeral=True)

        opener_id, partner_id = t_info.get("opener_id"), t_info.get("partner_id")
        uid = interaction.user.id
        if partner_id:
            allowed = uid in (opener_id, partner_id)
        else:
            allowed = not is_staff_or_mm(interaction.user, interaction.guild)
        if not allowed:
            return await interaction.response.send_message("❌ Only the two traders can sign this contract.", ephemeral=True)

        signed = t_info.setdefault("signed_by", [])
        if uid in signed:
            return await interaction.response.send_message("✅ You already signed!", ephemeral=True)
        signed.append(uid)
        if len(signed) >= 2:
            t_info["locked"] = True
        save_data(data)

        sig_mentions = ", ".join(f"<@{u}> ✅" for u in signed)
        status = f"{sig_mentions} — **🔒 CONTRACT LOCKED!**" if len(signed) >= 2 else f"{sig_mentions} (Waiting for 2nd trader)"
        await interaction.response.edit_message(view=ContractView(t_info.get("your_offer", "Side A"), t_info.get("their_offer", "Side B"), status))


class OrderCardView(ui.LayoutView):
    def __init__(self, order_id: int = 0, poster_mention: str = "Trader", poster_avatar=None,
                 kind_label: str = "🟢 BUYING", offering: str = "Offer", looking_for: str = "Want",
                 notes: str = "None", accent: int = 0x06D6A0):
        super().__init__(timeout=None)
        btn_accept = ui.Button(label="Accept & Open MM Ticket", emoji="🤝", style=discord.ButtonStyle.success, custom_id="dealdeck:order:accept")
        btn_accept.callback = self.on_accept
        header = ui.TextDisplay(f"## {kind_label} ━━〔 ORDER #{order_id:03d} 〕━━\n▸ **Posted By:** {poster_mention}")
        hb = ui.Section(header, accessory=ui.Thumbnail(poster_avatar)) if poster_avatar else header
        self.add_item(
            ui.Container(
                hb,
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                ui.TextDisplay(f"▸ **Offering:** `{offering}`\n▸ **Looking For:** `{looking_for}`\n▸ **Notes:** {notes}"),
                ui.ActionRow(btn_accept),
                accent_colour=accent,
            )
        )

    async def on_accept(self, interaction: discord.Interaction):
        await handle_accept_order(interaction)


class TicketControlView(ui.LayoutView):
    def __init__(self, ticket_num: int = 0, ticket_type: str = "TICKET", opener_mention: str = "Trader",
                 opener_avatar=None, details: str = "Details", status: str = "Active", accent: int = 0x4CC9F0):
        super().__init__(timeout=None)
        btn_claim = ui.Button(label="Claim Ticket (MM)", emoji="🛡️", style=discord.ButtonStyle.primary, custom_id="dealdeck:ticket:claim")
        btn_complete = ui.Button(label="Complete & Auto-Vouch", emoji="✅", style=discord.ButtonStyle.success, custom_id="dealdeck:ticket:complete")
        btn_close = ui.Button(label="Close & Transcript", emoji="🔒", style=discord.ButtonStyle.danger, custom_id="dealdeck:ticket:close")
        btn_claim.callback = self.on_claim
        btn_complete.callback = self.on_complete
        btn_close.callback = self.on_close
        header_text = ui.TextDisplay(f"## 🎫 ━━〔 {ticket_type} #{ticket_num:03d} 〕━━ 🎫\n▸ **Opened By:** {opener_mention}\n▸ **Status:** {status}")
        hb = ui.Section(header_text, accessory=ui.Thumbnail(opener_avatar)) if opener_avatar else header_text
        self.add_item(
            ui.Container(
                hb,
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                ui.TextDisplay(details),
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                ui.TextDisplay("-# ⚠️ Always verify your Middleman's Role & User ID before trading."),
                ui.ActionRow(btn_claim, btn_complete, btn_close),
                accent_colour=accent,
            )
        )

    async def on_claim(self, interaction: discord.Interaction):
        if not is_staff_or_mm(interaction.user, interaction.guild):
            return await interaction.response.send_message("❌ Only a **Verified Middleman** or **Admin** can claim tickets.", ephemeral=True)
        data = load_data()
        t_key = str(interaction.channel.id)
        if t_key in data["tickets"]:
            if data["tickets"][t_key].get("claimed_by"):
                return await interaction.response.send_message(f"⚠️ Already claimed by <@{data['tickets'][t_key]['claimed_by']}>!", ephemeral=True)
            data["tickets"][t_key]["claimed_by"] = interaction.user.id
            save_data(data)
        cc = ui.LayoutView(timeout=None)
        cc.add_item(
            ui.Container(
                ui.Section(
                    ui.TextDisplay(f"### 🛡️ ━━〔 MIDDLEMAN ASSIGNED 〕━━ 🛡️\n▸ **Middleman:** {interaction.user.mention}\n▸ **User ID:** `{interaction.user.id}`\n-# Wait for MM instructions before sending items."),
                    accessory=ui.Thumbnail(interaction.user.display_avatar.url),
                ),
                accent_colour=0x06D6A0,
            )
        )
        await interaction.response.send_message(view=cc)

    async def on_complete(self, interaction: discord.Interaction):
        if not is_staff_or_mm(interaction.user, interaction.guild):
            return await interaction.response.send_message("❌ Only Middleman/Admin can complete trades.", ephemeral=True)
        await interaction.response.send_modal(CompleteVouchModal())

    async def on_close(self, interaction: discord.Interaction):
        ch, guild = interaction.channel, interaction.guild
        data = load_data()
        t_info = data["tickets"].get(str(ch.id), {})
        opener_id = t_info.get("opener_id")
        if interaction.user.id != opener_id and not is_staff_or_mm(interaction.user, guild):
            return await interaction.response.send_message("❌ Only opener or Staff/MM can close this ticket.", ephemeral=True)
        await interaction.response.send_message("🔒 Saving transcript & closing ticket in 5 seconds...")

        lines = [f"=== DealDeck Ticket Transcript: #{ch.name} ===", f"Closed by: {interaction.user} ({interaction.user.id})", ""]
        try:
            async for msg in ch.history(limit=250, oldest_first=True):
                lines.append(f"[{msg.created_at.strftime('%Y-%m-%d %H:%M UTC')}] {msg.author}: {msg.content or '[Embed / Component / Attachment]'}")
        except Exception:
            lines.append("[Unable to read messages]")
        raw_transcript = "\n".join(lines).encode("utf-8")

        logs_ch = find_channel_by_keyword(guild, "ticket-logs")
        if isinstance(logs_ch, discord.TextChannel):
            audit = ui.LayoutView(timeout=None)
            audit.add_item(
                ui.Container(
                    ui.TextDisplay(f"### 📁 ━━〔 TICKET ARCHIVE LOG 〕━━ 📁\n▸ **Channel:** `{ch.name}`\n▸ **Type:** `{t_info.get('type', 'Ticket')}`\n▸ **Opener:** <@{opener_id}>\n▸ **Closed By:** {interaction.user.mention}"),
                    accent_colour=0x4CC9F0,
                )
            )
            try:
                await logs_ch.send(view=audit)
                await logs_ch.send(file=discord.File(io.BytesIO(raw_transcript), filename=f"{ch.name}.txt"))
            except Exception:
                pass

        if opener_id:
            try:
                opener = guild.get_member(opener_id) or await guild.fetch_member(opener_id)
                if opener:
                    await opener.send(content=f"📄 Transcript for `{ch.name}` in **◈・DealDeck**:", file=discord.File(io.BytesIO(raw_transcript), filename=f"{ch.name}.txt"))
            except Exception:
                pass

        data = load_data()
        if str(ch.id) in data["tickets"]:
            del data["tickets"][str(ch.id)]
            save_data(data)
            web_cache_invalidate()
        await asyncio.sleep(5)
        try:
            await ch.delete(reason=f"Closed by {interaction.user}")
        except Exception:
            pass


async def _mod_record(interaction: discord.Interaction):
    if not is_staff_or_mm(interaction.user, interaction.guild):
        await interaction.response.send_message("❌ Staff only.", ephemeral=True)
        return None, None
    data = load_data()
    rec = data.get("mod_logs", {}).get(str(interaction.message.id))
    if not rec:
        await interaction.response.send_message("❌ Log record not found (it may be too old).", ephemeral=True)
        return None, None
    return data, rec


async def _clear_timeout(guild: discord.Guild, user_id: int, reason: str):
    member = guild.get_member(user_id)
    if member and member.is_timed_out():
        try:
            await member.timeout(None, reason=reason)
        except Exception:
            pass


class ModLogView(ui.LayoutView):
    def __init__(self, summary: str = "AutoMod log", status: str = "🟡 Awaiting staff review",
                 accent: int = 0xEF476F, disabled: bool = False):
        super().__init__(timeout=None)
        b_undo = ui.Button(label="Undo", emoji="↩️", style=discord.ButtonStyle.secondary, custom_id="dealdeck:mod:undo", disabled=disabled)
        b_ban = ui.Button(label="Ban", emoji="🔨", style=discord.ButtonStyle.danger, custom_id="dealdeck:mod:ban", disabled=disabled)
        b_flag = ui.Button(label="Flag as Scammer", emoji="🚨", style=discord.ButtonStyle.primary, custom_id="dealdeck:mod:flag", disabled=disabled)
        b_undo.callback = self.on_undo
        b_ban.callback = self.on_ban
        b_flag.callback = self.on_flag
        self.add_item(
            ui.Container(
                ui.TextDisplay(f"{summary}\n▸ **Status:** {status}"),
                ui.ActionRow(b_undo, b_ban, b_flag),
                accent_colour=accent,
            )
        )

    async def on_undo(self, interaction: discord.Interaction):
        data, rec = await _mod_record(interaction)
        if not rec:
            return
        await interaction.response.defer()
        uid = rec["user_id"]
        if rec.get("strike_id"):
            remove_strike(data, str(uid), rec["strike_id"])
            save_data(data)
        await _clear_timeout(interaction.guild, uid, f"AutoMod undone by {interaction.user}")
        verb = "↩️ Undone" if rec.get("type") == "automod" else "✅ Dismissed"
        await interaction.edit_original_response(
            view=ModLogView(rec["summary"], f"{verb} by {interaction.user.mention}", 0x4CC9F0, disabled=True)
        )

    async def on_ban(self, interaction: discord.Interaction):
        data, rec = await _mod_record(interaction)
        if not rec:
            return
        await interaction.response.defer()
        try:
            await interaction.guild.ban(discord.Object(id=rec["user_id"]), reason=f"AutoMod review by {interaction.user}")
        except discord.Forbidden:
            return await interaction.followup.send("❌ I don't have permission to ban that user (check my role position).", ephemeral=True)
        except Exception as e:
            return await interaction.followup.send(f"❌ Ban failed: {e}", ephemeral=True)
        await interaction.edit_original_response(
            view=ModLogView(rec["summary"], f"🔨 Banned by {interaction.user.mention}", 0x6C757D, disabled=True)
        )

    async def on_flag(self, interaction: discord.Interaction):
        data, rec = await _mod_record(interaction)
        if not rec:
            return
        await interaction.response.defer()
        data["scammers"][str(rec["user_id"])] = (rec.get("reason") or "Flagged by staff via AutoMod")[:200]
        save_data(data)
        web_cache_invalidate()
        await interaction.edit_original_response(
            view=ModLogView(rec["summary"], f"🚨 Flagged as scammer by {interaction.user.mention}", rec.get("accent", 0xEF476F))
        )


class AppealView(ui.LayoutView):
    def __init__(self, summary: str = "AutoMod appeal", status: str = "🟡 Awaiting staff decision", disabled: bool = False):
        super().__init__(timeout=None)
        b_ok = ui.Button(label="Approve", emoji="✅", style=discord.ButtonStyle.success, custom_id="dealdeck:appeal:approve", disabled=disabled)
        b_no = ui.Button(label="Deny", emoji="❌", style=discord.ButtonStyle.danger, custom_id="dealdeck:appeal:deny", disabled=disabled)
        b_ok.callback = self.on_approve
        b_no.callback = self.on_deny
        self.add_item(
            ui.Container(
                ui.TextDisplay(f"{summary}\n▸ **Status:** {status}"),
                ui.ActionRow(b_ok, b_no),
                accent_colour=0x4CC9F0,
            )
        )

    async def _notify(self, interaction: discord.Interaction, user_id: int, text: str):
        try:
            user = interaction.guild.get_member(user_id) or await interaction.client.fetch_user(user_id)
            await user.send(text)
        except Exception:
            pass

    async def on_approve(self, interaction: discord.Interaction):
        data, rec = await _mod_record(interaction)
        if not rec:
            return
        await interaction.response.defer()
        uid = rec["user_id"]
        remove_strike(data, str(uid))
        save_data(data)
        await _clear_timeout(interaction.guild, uid, f"Appeal approved by {interaction.user}")
        await self._notify(interaction, uid, "✅ Your AutoMod appeal in **◈・DealDeck** was **approved**. One strike was removed. Thanks for your patience!")
        await interaction.edit_original_response(
            view=AppealView(rec["summary"], f"✅ Approved by {interaction.user.mention}", disabled=True)
        )

    async def on_deny(self, interaction: discord.Interaction):
        data, rec = await _mod_record(interaction)
        if not rec:
            return
        await interaction.response.defer()
        await self._notify(interaction, rec["user_id"], "❌ Your AutoMod appeal in **◈・DealDeck** was **denied** by staff. Please follow the server rules.")
        await interaction.edit_original_response(
            view=AppealView(rec["summary"], f"❌ Denied by {interaction.user.mention}", disabled=True)
        )


class ServerReportsPanelView(ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @ui.button(label="Report a server", emoji="🚨", style=discord.ButtonStyle.danger, custom_id="dealdeck:report:server")
    async def report_server(self, interaction: discord.Interaction, _: ui.Button):
        await interaction.response.send_modal(ReportServerModal())

    @ui.button(label="Report a user", emoji="👤", style=discord.ButtonStyle.secondary, custom_id="dealdeck:report:user")
    async def report_user(self, interaction: discord.Interaction, _: ui.Button):
        await interaction.response.send_modal(ReportUserModal())


class ServerCheckView(ui.View):
    def __init__(self, status: str, invite_code: str):
        super().__init__(timeout=300)
        if status in {"unreported", "pending"}:
            report_button = ui.Button(label="Report", style=discord.ButtonStyle.danger)

            async def report_callback(interaction: discord.Interaction):
                await interaction.response.send_modal(ReportServerModal(invite_code))

            report_button.callback = report_callback
            self.add_item(report_button)
        elif status == "trusted":
            self.add_item(ui.Button(
                label="Invite",
                style=discord.ButtonStyle.link,
                url=f"https://discord.gg/{invite_code}",
            ))


def _traderie_catalog_item_embed(
    item: dict,
    game: str,
    footer_text: str,
    value_limit: int = 6,
    all_values: bool = False,
):
    source_url = f"https://traderie.com/{game}"
    title = discord.utils.escape_markdown(discord.utils.escape_mentions(item["name"]))
    embed = discord.Embed(title=title, color=0x5865F2, url=source_url)
    details = []
    if item.get("type"):
        details.append(f"**Type:** {discord.utils.escape_markdown(item['type'])}")

    values = item.get("values", [])
    display_values = values if all_values else _display_traderie_values(item, limit=value_limit)
    if display_values:
        shown = 0
        for value in display_values:
            line = (
                f"**{discord.utils.escape_markdown(value['variant'])}** — "
                f"`{_format_value_number(value['value'])}` ({value['type']})"
            )
            if len("\n".join(details + [line])) > 3800:
                break
            details.append(line)
            shown += 1
        if shown < len(values):
            details.append(f"{len(values) - shown} more variants")
    else:
        details.append("No current value listed.")
    embed.description = "\n".join(details)

    image_url = _safe_embed_image_url(item.get("image", ""))
    if image_url:
        embed.set_thumbnail(url=image_url)
    embed.set_footer(text=footer_text)
    return embed


def _discord_embed_text_length(embed: discord.Embed) -> int:
    footer_text = embed.footer.text or ""
    author_name = embed.author.name or ""
    return (
        len(embed.title or "")
        + len(embed.description or "")
        + len(footer_text)
        + len(author_name)
        + sum(len(field.name) + len(field.value) for field in embed.fields)
    )


def _chunk_catalog_embeds(embeds: list) -> list:
    messages = []
    current = []
    current_text_length = 0
    for embed in embeds:
        embed_text_length = _discord_embed_text_length(embed)
        if embed_text_length > DISCORD_EMBED_TEXT_LIMIT:
            raise ValueError("A catalog embed exceeds Discord's text limit.")
        if current and (
            len(current) >= 10
            or current_text_length + embed_text_length > DISCORD_EMBED_TEXT_LIMIT - 200
        ):
            messages.append(current)
            current = []
            current_text_length = 0
        current.append(embed)
        current_text_length += embed_text_length
    if current:
        messages.append(current)
    return messages


class ValueCatalogView(ui.View):
    def __init__(self, game: str, records: list):
        super().__init__(timeout=600)
        game_info = _resolve_traderie_game(game)
        self.game = game_info[0] if isinstance(game_info, tuple) else game
        self.game_label = game_info[1] if isinstance(game_info, tuple) else game
        self.loaded_pages = {0: records}
        self.current_page = 0
        self.window_start = 0
        self.last_page = None
        self.end_of_catalog = False

        self.page_buttons = []
        for index in range(VALUE_LIST_PAGES_PER_WINDOW):
            button = ui.Button(
                label=str(index + 1),
                style=discord.ButtonStyle.secondary,
                row=0,
            )
            button.callback = self._page_callback(index)
            self.page_buttons.append(button)
            self.add_item(button)

        self.previous_window_button = ui.Button(
            label="‹",
            style=discord.ButtonStyle.secondary,
            disabled=True,
            row=1,
        )
        self.previous_window_button.callback = self.previous_window
        self.more_window_button = ui.Button(
            label="More ›",
            style=discord.ButtonStyle.primary,
            row=1,
        )
        self.more_window_button.callback = self.more_window
        self.add_item(self.previous_window_button)
        self.add_item(self.more_window_button)
        self._remember_catalog_page(0, records)
        self.update_buttons()

    def current_records(self) -> list:
        return self.loaded_pages[self.current_page // VALUE_LIST_PAGES_PER_WINDOW]

    def current_offset(self) -> int:
        return (self.current_page % VALUE_LIST_PAGES_PER_WINDOW) * VALUE_LIST_ITEMS_PER_PAGE

    def _remember_catalog_page(self, page: int, records: list):
        self.loaded_pages[page] = records
        if len(records) < TRADERIE_CATALOG_PAGE_SIZE:
            last_page = (
                page * VALUE_LIST_PAGES_PER_WINDOW
                + (len(records) + VALUE_LIST_ITEMS_PER_PAGE - 1) // VALUE_LIST_ITEMS_PER_PAGE
                - 1
            )
            if self.last_page is None or last_page < self.last_page:
                self.last_page = last_page

    async def _load_catalog_page(self, page: int):
        if page in self.loaded_pages:
            return self.loaded_pages[page], "ok"
        records, note, _ = await traderie_catalog_page(self.game, page)
        if records is not None:
            self._remember_catalog_page(page, records)
        return records, note

    def _page_callback(self, button_index: int):
        async def callback(interaction: discord.Interaction):
            page = self.window_start + button_index
            await self.select_page(interaction, page)
        return callback

    def render_embeds(self) -> list:
        offset = self.current_offset()
        visible = self.current_records()[offset:offset + VALUE_LIST_ITEMS_PER_PAGE]
        return [
            _traderie_catalog_item_embed(
                item,
                self.game,
                f"Traderie • page {self.current_page + 1}",
            )
            for item in visible
        ]

    def content(self) -> str:
        offset = self.current_offset()
        visible_count = len(self.current_records()[offset:offset + VALUE_LIST_ITEMS_PER_PAGE])
        first_item = self.current_page * VALUE_LIST_ITEMS_PER_PAGE + 1
        last_item = first_item + visible_count - 1
        end_note = " • End of catalog" if self.end_of_catalog else ""
        return (
            f"**{self.game_label} values** · page {self.current_page + 1}, "
            f"items {first_item}–{last_item} • Traderie: <https://traderie.com/{self.game}>{end_note}"
        )

    def update_buttons(self):
        for index, button in enumerate(self.page_buttons):
            page = self.window_start + index
            button.label = str(page + 1)
            button.style = (
                discord.ButtonStyle.success
                if page == self.current_page
                else discord.ButtonStyle.secondary
            )
            button.disabled = page == self.current_page or (
                self.last_page is not None and page > self.last_page
            )
        self.previous_window_button.disabled = self.window_start == 0
        self.more_window_button.disabled = self.end_of_catalog or (
            self.last_page is not None
            and self.window_start + VALUE_LIST_PAGES_PER_WINDOW > self.last_page
        )

    async def select_page(self, interaction: discord.Interaction, page: int):
        await interaction.response.defer()
        api_page = page // VALUE_LIST_PAGES_PER_WINDOW
        records, note = await self._load_catalog_page(api_page)
        if records is None:
            return await interaction.followup.send(
                f"Couldn't load that Traderie catalog page: {note[:500]}",
                ephemeral=True,
            )
        offset = (page % VALUE_LIST_PAGES_PER_WINDOW) * VALUE_LIST_ITEMS_PER_PAGE
        if offset >= len(records):
            self.end_of_catalog = True
            self.update_buttons()
            return await interaction.edit_original_response(content=self.content(), view=self)
        self.current_page = page
        self.end_of_catalog = False
        self.update_buttons()
        await interaction.edit_original_response(content=self.content(), embeds=self.render_embeds(), view=self)

    async def previous_window(self, interaction: discord.Interaction):
        await interaction.response.defer()
        self.window_start = max(0, self.window_start - VALUE_LIST_PAGES_PER_WINDOW)
        previous_group_end = self.window_start + VALUE_LIST_PAGES_PER_WINDOW - 1
        self.current_page = (
            min(previous_group_end, self.last_page)
            if self.last_page is not None
            else previous_group_end
        )
        self.end_of_catalog = False
        self.update_buttons()
        await interaction.edit_original_response(
            content=self.content(),
            embeds=self.render_embeds(),
            view=self,
        )

    async def more_window(self, interaction: discord.Interaction):
        await interaction.response.defer()
        next_window_start = self.window_start + VALUE_LIST_PAGES_PER_WINDOW
        api_page = next_window_start // VALUE_LIST_PAGES_PER_WINDOW
        records, note = await self._load_catalog_page(api_page)
        if records is None:
            return await interaction.followup.send(
                f"Couldn't load more Traderie catalog pages: {note[:500]}",
                ephemeral=True,
            )
        if not records or (
            self.last_page is not None and next_window_start > self.last_page
        ):
            self.end_of_catalog = True
            self.update_buttons()
            return await interaction.edit_original_response(content=self.content(), view=self)
        self.window_start = next_window_start
        self.current_page = next_window_start
        self.end_of_catalog = False
        self.update_buttons()
        await interaction.edit_original_response(
            content=self.content(),
            embeds=self.render_embeds(),
            view=self,
        )


class ValueLookupModal(ui.Modal, title="Check an Item's Value"):
    game = ui.TextInput(
        label="Game",
        placeholder="Adopt Me, MM2, Blade Ball...",
        max_length=40,
    )
    item = ui.TextInput(
        label="Item and variant",
        placeholder="NFR Turtle",
        max_length=100,
    )

    async def on_submit(self, interaction: discord.Interaction):
        item_query = self.item.value.strip()
        game_info = _resolve_traderie_game(self.game.value.strip(), item_query)
        if not isinstance(game_info, tuple):
            return await interaction.response.send_message(
                embed=_value_error_embed(
                    item_query,
                    "Choose a supported game: MM2, Adopt Me, Baddies, Blade Ball, Pet Simulator 99, or Anime Adventures.",
                ),
                ephemeral=True,
            )

        game_slug = game_info[0]
        await interaction.response.defer(ephemeral=True, thinking=True)
        records, note, resolved_game = await traderie_lookup_records(item_query, game_slug)
        if not records:
            print(f"[Value Panel] {note}")
            return await _deliver_value_embed(
                interaction,
                _value_error_embed(item_query, "No current value was found."),
            )

        data = load_data()
        _record_value_history(data, resolved_game or game_slug, item_query, records)
        save_data(data)
        await _deliver_value_embed(interaction, _value_lookup_embed(records, item_query))


class ValueLookupPanel(ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        lookup_button = ui.Button(
            label="Check a value",
            emoji="🔎",
            style=discord.ButtonStyle.primary,
            custom_id="dealdeck:values:lookup",
        )
        lookup_button.callback = self.open_lookup
        self.add_item(lookup_button)

    async def open_lookup(self, interaction: discord.Interaction):
        await interaction.response.send_modal(ValueLookupModal())


class ServerReportReviewView(ui.View):
    def __init__(self, report_id: str, report_type: str, disabled: bool = False):
        super().__init__(timeout=None)
        self.report_id = report_id
        self.report_type = report_type
        if report_type == "server":
            trusted = ui.Button(
                label="Mark Trusted", emoji="✅", style=discord.ButtonStyle.success,
                custom_id=f"dealdeck:report:{report_id}:trusted", disabled=disabled,
            )
            scam = ui.Button(
                label="Mark Scam", emoji="🚨", style=discord.ButtonStyle.danger,
                custom_id=f"dealdeck:report:{report_id}:scam", disabled=disabled,
            )
            trusted.callback = self.mark_trusted
            scam.callback = self.mark_scam
            self.add_item(trusted)
            self.add_item(scam)
        else:
            flag = ui.Button(
                label="Flag User", emoji="🚨", style=discord.ButtonStyle.danger,
                custom_id=f"dealdeck:report:{report_id}:flag", disabled=disabled,
            )
            flag.callback = self.flag_user
            self.add_item(flag)
        dismiss = ui.Button(
            label="Dismiss", emoji="🗑️", style=discord.ButtonStyle.secondary,
            custom_id=f"dealdeck:report:{report_id}:dismiss", disabled=disabled,
        )
        dismiss.callback = self.dismiss
        self.add_item(dismiss)

    async def mark_trusted(self, interaction: discord.Interaction):
        await self._review(interaction, "trusted")

    async def mark_scam(self, interaction: discord.Interaction):
        await self._review(interaction, "scam")

    async def flag_user(self, interaction: discord.Interaction):
        await self._review(interaction, "flagged")

    async def dismiss(self, interaction: discord.Interaction):
        await self._review(interaction, "dismissed")

    async def _review(self, interaction: discord.Interaction, decision: str):
        if interaction.user.id not in ALLOWED_USER_IDS:
            return await interaction.response.send_message("❌ Only the bot owner can review reports.", ephemeral=True)
        data = load_data()
        report = data.get("server_reports", {}).get(self.report_id)
        if not report:
            return await interaction.response.send_message("❌ This report record no longer exists.", ephemeral=True)
        if report.get("status") != "pending":
            return await interaction.response.send_message("ℹ️ This report has already been reviewed.", ephemeral=True)

        if report["type"] == "server":
            server_id = str(report["server_id"])
            if decision in {"trusted", "scam"}:
                data.setdefault("server_registry", {})[server_id] = {
                    "status": decision,
                    "metadata": report["metadata"],
                    "reason": report["reason"],
                    "reviewed_by": interaction.user.id,
                    "reviewed_at": int(time.time()),
                }
            elif data.get("server_registry", {}).get(server_id, {}).get("status") == "pending":
                another_pending = any(
                    key != self.report_id
                    and item.get("type") == "server"
                    and str(item.get("server_id")) == server_id
                    and item.get("status") == "pending"
                    for key, item in data.get("server_reports", {}).items()
                )
                if not another_pending:
                    data["server_registry"].pop(server_id, None)
        elif decision == "flagged":
            user_id = str(report["target_user_id"])
            data.setdefault("scammers", {})[user_id] = f"Owner-reviewed user report: {report['reason'][:180]}"
            web_cache_invalidate()
        report["status"] = decision
        report["reviewed_by"] = interaction.user.id
        report["reviewed_at"] = int(time.time())
        save_data(data)

        if interaction.message and interaction.message.embeds:
            embed = interaction.message.embeds[0].copy()
            label = {
                "trusted": "Marked trusted",
                "scam": "Marked as scam",
                "flagged": "User flagged for staff visibility",
                "dismissed": "Dismissed",
            }[decision]
            embed.add_field(
                name="Review decision",
                value=f"**{label}** by <@{interaction.user.id}> • <t:{report['reviewed_at']}:R>",
                inline=False,
            )
            await interaction.response.edit_message(
                embed=embed,
                view=ServerReportReviewView(self.report_id, self.report_type, disabled=True),
            )
        else:
            await interaction.response.send_message("✅ Report reviewed.", ephemeral=True)


class MMPanelView(ui.LayoutView):
    def __init__(self, banner_media=MM_BANNER_URL, guild_icon_url=None):
        super().__init__(timeout=None)
        btn_mm = ui.Button(label="Request Middleman", emoji="⚖️", style=discord.ButtonStyle.success, custom_id="dealdeck:mm:request")
        btn_claim = ui.Button(label="Insurance Claim", emoji="🛡️", style=discord.ButtonStyle.primary, custom_id="dealdeck:mm:insurance")
        btn_support = ui.Button(label="General Support", emoji="💬", style=discord.ButtonStyle.secondary, custom_id="dealdeck:mm:support")
        btn_mm.callback = self.on_request_mm
        btn_claim.callback = self.on_insurance
        btn_support.callback = self.on_support

        header_text = ui.TextDisplay("## ⚖️ ━━〔 MIDDLEMAN & SUPPORT HUB 〕━━ ⚖️\n-# Safe, fast, and insured trading inside **◈・DealDeck**.")
        hb = ui.Section(header_text, accessory=ui.Thumbnail(guild_icon_url)) if guild_icon_url else header_text
        info_text = ui.TextDisplay(
            "### 📋 Before Opening a Ticket\n"
            "▸ **Agree First:** Both traders must agree on items & values before opening.\n"
            "▸ **Verify Staff:** Always check the **Verified Middleman** role & User ID.\n"
            "▸ **Auto-Trust Score:** Completed MM trades earn **Trust Points & Deck Coins**!\n\n"
            "-# Select a button below to open your private ticket:"
        )
        sep = ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        parts = [hb, sep, info_text]
        if banner_media:
            parts.append(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
            parts.append(ui.MediaGallery(discord.MediaGalleryItem(media=banner_media, description="DealDeck Middleman Hub")))
        parts.append(ui.ActionRow(btn_mm, btn_claim, btn_support))
        self.add_item(ui.Container(*parts, accent_colour=0x4CC9F0))

    async def on_request_mm(self, interaction: discord.Interaction):
        await interaction.response.send_modal(MiddlemanRequestModal())

    async def on_insurance(self, interaction: discord.Interaction):
        await interaction.response.send_modal(InsuranceClaimModal())

    async def on_support(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild, user = interaction.guild, interaction.user
        t_num, _ = reserve_ticket(user.id)
        cat = await get_ticket_category(guild)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        mm_role = discord.utils.get(guild.roles, name=MM_ROLE_NAME)
        if mm_role:
            overwrites[mm_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True)
        clean_name = re.sub(r"[^a-z0-9]", "", user.name.lower())[:10] or "user"
        ch = await guild.create_text_channel(name=f"💬・support-{t_num:03d}-{clean_name}", category=cat, overwrites=overwrites)
        register_ticket(ch.id, {"num": t_num, "type": "Support", "opener_id": user.id, "partner_id": None, "claimed_by": None})
        await ch.send(content=f"{user.mention} — How can our team help you?")
        await ch.send(view=TicketControlView(
            ticket_num=t_num, ticket_type="💬 GENERAL SUPPORT", opener_mention=user.mention,
            opener_avatar=user.display_avatar.url,
            details="### 💬 Support Details\n▸ Explain your question or report below.",
            status="🟢 Open — Staff will reply shortly", accent=0x06D6A0,
        ))
        await interaction.followup.send(f"✅ Support ticket created: {ch.mention}", ephemeral=True)


class SelfRolesView(ui.LayoutView):
    def __init__(self, guild_icon_url=None):
        super().__init__(timeout=None)
        ping_options = [discord.SelectOption(label=name, value=name, emoji=emoji, description=desc) for name, _, emoji, desc in PING_ROLES]
        ping_select = ui.Select(
            placeholder="🔔 Select Dutch Auctions, Value Alerts & Swap Meets...",
            min_values=0, max_values=len(PING_ROLES), options=ping_options, custom_id="dealdeck:roles:pings_only",
        )
        ping_select.callback = self.on_ping_select
        header_text = ui.TextDisplay("## 🎭 ━━〔 NOTIFICATION ROLES 〕━━ 🎭\n-# Choose which live DealDeck alerts you want to receive.")
        hb = ui.Section(header_text, accessory=ui.Thumbnail(guild_icon_url)) if guild_icon_url else header_text
        body = ui.TextDisplay(
            "### 🔔 Available Alert Pings\n"
            "▸ **🔨 Auction Pings** — Live reverse-price Dutch Auctions\n"
            "▸ **💹 Value Alerts** — Real-time Value Board & market shifts\n"
            "▸ **🎉 Swap Meet Pings** — Weekend live voice trade fairs\n"
            "-# 💡 Add or remove pings anytime using the dropdown below."
        )
        self.add_item(
            ui.Container(
                hb,
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                body,
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                ui.ActionRow(ping_select),
                accent_colour=0x9D4EDD,
            )
        )

    async def on_ping_select(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild, member = interaction.guild, interaction.user
        selected = interaction.data.get("values", [])
        added, removed = [], []
        for role_name, color_hex, _, _ in PING_ROLES:
            role = await get_or_create_role(guild, role_name, color_hex)
            if not role:
                continue
            if role_name in selected and role not in member.roles:
                try:
                    await member.add_roles(role)
                    added.append(role.name)
                except discord.Forbidden:
                    return await interaction.followup.send("❌ Drag my bot role **above** the ping roles in Server Settings!", ephemeral=True)
            elif role_name not in selected and role in member.roles:
                try:
                    await member.remove_roles(role)
                    removed.append(role.name)
                except discord.Forbidden:
                    pass
        msg = "✅ **Notification Roles Updated!**"
        if added:
            msg += f"\n▸ Added: {', '.join(added)}"
        if removed:
            msg += f"\n▸ Removed: {', '.join(removed)}"
        await interaction.followup.send(msg, ephemeral=True)


class ShopView(ui.LayoutView):
    def __init__(self, coins: int = 0):
        super().__init__(timeout=None)
        b1 = ui.Button(label="Fast-Pass MM (100 Coins)", emoji="⚡", style=discord.ButtonStyle.primary, custom_id="dealdeck:shop:fastpass")
        b2 = ui.Button(label="VIP Trader Role (250 Coins)", emoji="🌟", style=discord.ButtonStyle.success, custom_id="dealdeck:shop:vip")
        b1.callback = self.buy_fastpass
        b2.callback = self.buy_vip
        self.add_item(
            ui.Container(
                ui.TextDisplay(
                    f"## 🪙 ━━〔 DEALDECK PERKS SHOP 〕━━ 🪙\n"
                    f"▸ **Your Balance:** `{coins} Deck Coins`\n\n"
                    f"▸ **⚡ Fast-Pass MM (`100 Coins`):** Priority status on your next MM ticket!\n"
                    f"▸ **🌟 VIP Trader Role (`250 Coins`):** Exclusive gold community badge."
                ),
                ui.ActionRow(b1, b2),
                accent_colour=0xFFD166,
            )
        )

    async def buy_fastpass(self, interaction: discord.Interaction):
        data = load_data()
        rec = get_user_record(data, str(interaction.user.id))
        if rec["coins"] < 100:
            return await interaction.response.send_message(f"❌ Need `100 Coins` (You have `{rec['coins']}`).", ephemeral=True)
        rec["coins"] -= 100
        rec["fast_pass"] += 1
        save_data(data)
        await interaction.response.send_message(f"⚡ Bought **1x Fast-Pass MM**! Balance: `{rec['coins']}`.", ephemeral=True)

    async def buy_vip(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        data = load_data()
        rec = get_user_record(data, str(interaction.user.id))
        if rec["coins"] < 250:
            return await interaction.followup.send(f"❌ Need `250 Coins` (You have `{rec['coins']}`).", ephemeral=True)
        role = await get_or_create_role(interaction.guild, "🌟 VIP Trader", 0xFFD166)
        if not role:
            return await interaction.followup.send("❌ I couldn't create the VIP role. Check my permissions.", ephemeral=True)
        if role in interaction.user.roles:
            return await interaction.followup.send("🌟 You already own **VIP Trader**!", ephemeral=True)
        try:
            await interaction.user.add_roles(role)
        except discord.Forbidden:
            return await interaction.followup.send("❌ Drag my bot role **above** the VIP role in Server Settings!", ephemeral=True)
        data = load_data()
        rec = get_user_record(data, str(interaction.user.id))
        rec["coins"] -= 250
        save_data(data)
        await interaction.followup.send(f"🌟 Unlocked **VIP Trader**! Balance: `{rec['coins']}`.", ephemeral=True)


class DutchAuctionView(ui.LayoutView):
    def __init__(self, item_name: str, price: int, min_price: int, drop_amt: int, currency: str, guild_icon=None):
        super().__init__(timeout=None)
        self.item_name, self.current_price, self.min_price, self.drop_amt, self.currency = item_name, price, min_price, drop_amt, currency
        self.claimed, self.winner, self.guild_icon = False, None, guild_icon
        self._build()

    def _build(self):
        self.clear_items()
        btn_claim = ui.Button(
            label=f"CLAIM NOW ({self.current_price:,} {self.currency})" if not self.claimed else "CLAIMED ✅",
            emoji="⚡",
            style=discord.ButtonStyle.success if not self.claimed else discord.ButtonStyle.secondary,
            disabled=self.claimed,
            custom_id="dealdeck:auction:claim_live",
        )
        btn_claim.callback = self.on_claim
        status_line = (
            f"🟢 **LIVE — Drops by `{self.drop_amt:,} {self.currency}`!**"
            if not self.claimed else f"🏆 **WON BY {self.winner.mention}!**"
        )
        header = ui.TextDisplay("## 🔨 ━━〔 LIVE DUTCH AUCTION 〕━━ 🔨\n-# First trader to click **CLAIM NOW** wins!")
        hb = ui.Section(header, accessory=ui.Thumbnail(self.guild_icon)) if self.guild_icon else header
        self.add_item(
            ui.Container(
                hb,
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                ui.TextDisplay(f"▸ **Item:** `{self.item_name}`\n▸ **Price:** **`{self.current_price:,} {self.currency}`**\n▸ **Floor:** `{self.min_price:,} {self.currency}`\n▸ **Status:** {status_line}"),
                ui.ActionRow(btn_claim),
                accent_colour=0xF77F00 if not self.claimed else 0x06D6A0,
            )
        )

    async def on_claim(self, interaction: discord.Interaction):
        if self.claimed:
            return await interaction.response.send_message("❌ Already claimed!", ephemeral=True)
        self.claimed, self.winner = True, interaction.user
        self._build()
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(f"🎉 **SOLD!** {interaction.user.mention} won **{self.item_name}** for **{self.current_price:,} {self.currency}**!")


# ===================== BOT CLASS + WEB SERVER + AI AUTOMOD =====================
class DealDeckTree(app_commands.CommandTree):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.guild is None:
            await interaction.response.send_message("❌ DealDeck commands only work inside the server.", ephemeral=True)
            return False
        return True

    async def on_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        print(f"[Command Error] {error!r}")
        msg = "❌ Something went wrong running that command."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except Exception:
            pass


class DealDeckBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        intents.presences = True
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents, tree_cls=DealDeckTree)
        self._web_cache = {"ts": 0, "payload": None}
        self.live_auction_info = None
        self._automod_cooldown = {}
        self._message_history = {}
        self._spam_action_cooldown = {}
        self._synced = False
        self._web_runner = None
        self._web_started = False
        self._web_oauth_states = {}
        self._web_sessions = {}
        self._web_trade_cooldowns = {}
        self._web_trade_lock = asyncio.Lock()
        self._reminder_cd = {}
        self._impersonation_alerted = set()

    async def setup_hook(self):
        self.add_view(MMPanelView())
        self.add_view(ValueLookupPanel())
        self.add_view(SelfRolesView())
        self.add_view(TicketControlView())
        self.add_view(ContractView())
        self.add_view(ShopView())
        self.add_view(OrderCardView())
        self.add_view(ModLogView())
        self.add_view(AppealView())
        self.add_view(ServerReportsPanelView())
        for report_id, report in load_data().get("server_reports", {}).items():
            if report.get("status") == "pending" and report.get("log_message_id"):
                self.add_view(
                    ServerReportReviewView(report_id, report.get("type", "server")),
                    message_id=report["log_message_id"],
                )
        if WEB_ENABLED:
            await self.start_web_server()
        self.update_sidebar_counters.start()
        self.daily_summary_task.start()
        self.value_alert_task.start()

    async def close(self):
        if self._web_runner:
            try:
                await self._web_runner.cleanup()
            except Exception:
                pass
            self._web_runner = None
            self._web_started = False
        await super().close()

    async def on_ready(self):
        if not self._synced:
            self._synced = True
            for g in self.guilds:
                try:
                    self.tree.copy_global_to(guild=g)
                    await self.tree.sync(guild=g)
                except Exception as e:
                    print(f"[Sync Error] {g.name}: {e!r}")
        print(f"✅ DealDeck Bot Online as {self.user}!")
        if WEB_ENABLED:
            print(f"🌐 Multi-Page Website Live on port {WEB_PORT}")

    @tasks.loop(minutes=10)
    async def update_sidebar_counters(self):
        if not self.guilds:
            return
        guild = self.guilds[0]
        data = load_data()
        c_ids = data.get("counters", {})
        if not c_ids:
            return
        total_trades = sum(u.get("trades", 0) for u in data.get("users", {}).values()) // 2
        online_ids = set()
        for rid in TEAM_ROLE_IDS:
            role = guild.get_role(rid)
            if role:
                for m in role.members:
                    if not m.bot and m.status != discord.Status.offline:
                        online_ids.add(m.id)
        updates = {
            c_ids.get("members"): f"👥・Members: {guild.member_count}",
            c_ids.get("mms"): f"⚖️・Staff Online: {len(online_ids)}",
            c_ids.get("trades"): f"✅・Safe Trades: {total_trades}",
        }
        for cid, new_name in updates.items():
            ch = guild.get_channel(cid) if cid else None
            if ch:
                try:
                    if ch.name != new_name:
                        await ch.edit(name=new_name)
                except Exception:
                    pass

    @update_sidebar_counters.before_loop
    async def before_counters(self):
        await self.wait_until_ready()

    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        await self._check_impersonation(member)
        ch = member.guild.get_channel(WELCOME_CHANNEL_ID)
        if not isinstance(ch, discord.TextChannel):
            ch = find_channel_by_keyword(member.guild, "welcome") or find_channel_by_keyword(member.guild, "general")
        if not isinstance(ch, discord.TextChannel):
            return
        card = ui.LayoutView(timeout=None)
        card.add_item(
            ui.Container(
                ui.Section(
                    ui.TextDisplay(f"## 👋 ━━〔 WELCOME TO {member.guild.name} 〕━━ 👋\nHey {member.mention}! You are member **#{member.guild.member_count}**."),
                    accessory=ui.Thumbnail(member.display_avatar.url),
                ),
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                ui.TextDisplay("▸ Read `📜・rules` & `🛡️・insurance-vault`.\n▸ Open `🎫・request-mm` for safe Verified Middleman trades!"),
                accent_colour=0x06D6A0,
            )
        )
        try:
            await ch.send(view=card)
        except Exception:
            pass

    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if after.bot:
            return
        if before.display_name != after.display_name or before.display_avatar.key != after.display_avatar.key:
            await self._check_impersonation(after)

    async def _post_mod_log(self, guild, summary: str, user_id: int, reason: str, strike_id=None,
                            accent: int = 0xEF476F, kind: str = "automod"):
        log_ch = get_mod_log_channel(guild)
        if not log_ch:
            print(f"[AutoMod Log] No moderation log channel found in guild {guild.id}.")
            return None
        try:
            msg = await log_ch.send(view=ModLogView(summary=summary, accent=accent))
        except discord.Forbidden as exc:
            print(f"[AutoMod Log] Missing permissions in channel {log_ch.id}: {exc!r}")
            return None
        except discord.HTTPException as exc:
            print(f"[AutoMod Log] Failed to post in channel {log_ch.id}: {exc!r}")
            return None
        data = load_data()
        logs = data.setdefault("mod_logs", {})
        logs[str(msg.id)] = {
            "type": kind, "user_id": user_id, "strike_id": strike_id,
            "summary": summary, "reason": reason, "accent": accent,
        }
        while len(logs) > 500:
            logs.pop(next(iter(logs)))
        save_data(data)
        return msg

    async def _check_impersonation(self, member: discord.Member):
        try:
            reason = detect_impersonation(member, member.guild)
        except Exception:
            return
        if not reason:
            return
        key = (member.id, reason)
        if key in self._impersonation_alerted:
            return
        self._impersonation_alerted.add(key)
        summary = (
            f"### 🎭 ━━〔 POSSIBLE IMPERSONATOR 〕━━ 🎭\n"
            f"▸ **User:** {member.mention} (`{member.id}`)\n"
            f"▸ **Display Name:** `{discord.utils.escape_markdown(member.display_name)}`\n"
            f"▸ **Reason:** {discord.utils.escape_mentions(reason)}\n"
            f"-# Not punished automatically — please review."
        )
        await self._post_mod_log(member.guild, summary, member.id, reason, None, 0xFFD166, "impersonation")

    async def _reminder(self, message: discord.Message):
        now = time.time()
        if now - self._reminder_cd.get(message.author.id, 0) < 60:
            return
        self._reminder_cd[message.author.id] = now
        mm_ch = find_channel_by_keyword(message.guild, "request-mm")
        where = f" in {mm_ch.mention}" if mm_ch else " from the Middleman panel"
        try:
            await message.channel.send(
                f"💬 {message.author.mention} **Safety reminder:** never trade or go first in DMs! "
                f"Open an official **Middleman ticket**{where} so both sides are protected.",
                delete_after=20,
            )
        except Exception:
            pass

    async def _log_vouch_claim(self, message: discord.Message, reason: str):
        now = time.time()
        if now - self._reminder_cd.get(("v", message.author.id), 0) < 300:
            return
        self._reminder_cd[("v", message.author.id)] = now
        preview = discord.utils.escape_mentions(message.content[:200].replace("`", "'"))
        summary = (
            f"### 🧾 ━━〔 SUSPICIOUS VOUCH / PROOF CLAIM 〕━━ 🧾\n"
            f"▸ **User:** {message.author.mention} (`{message.author.id}`)\n"
            f"▸ **Channel:** {message.channel.mention}\n"
            f"▸ **Reason:** {discord.utils.escape_mentions(reason)}\n"
            f"▸ **Content:** `{preview}`\n"
            f"-# Message was NOT removed — check the vouch log and decide."
        )
        await self._post_mod_log(message.guild, summary, message.author.id, reason, None, 0xFFD166, "vouch")

    async def _bad_word_violation(self, message: discord.Message, reason: str):
        m = message.author.mention
        if AUTO_DELETE_BAD_WORDS:
            notice = f"🚫 {m} **Bad words are not allowed here.** Your message was removed — please delete the bad words and send it again without them."
        else:
            notice = f"🚫 {m} **Bad words are not allowed here.** Please delete the bad words from your message."
        author = message.author
        guild_name = message.guild.name
        channel_name = getattr(message.channel, "name", "a channel")
        await self._violation(message, "PROFANITY", reason, 1, notice, delete=AUTO_DELETE_BAD_WORDS)
        data = load_data()
        profanity_count = sum(
            1 for strike in active_strikes(data, str(author.id))
            if strike.get("cat") == "PROFANITY"
        )
        try:
            await author.send(
                f"🚫 **Bad word warning — {guild_name}**\n"
                f"Your message in **#{channel_name}** contained a bad word, so AutoMod flagged it.\n"
                f"Your message was removed. Your active count is **{profanity_count}/{BAD_WORD_TIMEOUT_THRESHOLD}**; "
                f"the timeout at {BAD_WORD_TIMEOUT_THRESHOLD} violations is **{BAD_WORD_TIMEOUT_MINUTES} minutes** "
                f"(strikes expire after {STRIKE_EXPIRY_DAYS} days). If this was a mistake, use `/appeal`."
            )
        except discord.Forbidden as exc:
            print(f"[AutoMod DM] Could not DM {author.id}: {exc!r}")
        except discord.HTTPException as exc:
            print(f"[AutoMod DM] DM failed for {author.id}: {exc!r}")

    async def _violation(self, message: discord.Message, category: str, reason: str,
                         weight: int = 1, notice: str = "", delete: bool = True):
        guild, member = message.guild, message.author
        uid = str(member.id)
        if delete:
            try:
                await message.delete()
            except discord.NotFound:
                pass
            except discord.Forbidden as exc:
                print(f"[AutoMod Delete] Missing permission for message {message.id}: {exc!r}")
            except discord.HTTPException as exc:
                print(f"[AutoMod Delete] Failed for message {message.id}: {exc!r}")

        data = load_data()
        strike_id, total, scam_count = add_strike(data, uid, category, reason, weight)
        profanity_count = sum(
            1 for strike in active_strikes(data, uid)
            if strike.get("cat") == "PROFANITY"
        )
        record_stat(data, category, uid)
        auto_flagged = False
        if category in SCAM_CATEGORIES and scam_count >= AUTO_FLAG_SCAM_VIOLATIONS and uid not in data["scammers"]:
            data["scammers"][uid] = f"Auto-flagged: repeated {category} violations"
            auto_flagged = True
        save_data(data)
        if auto_flagged:
            web_cache_invalidate()

        timeout_min = 0
        already_timed_out = False
        if category == "PROFANITY" and profanity_count >= BAD_WORD_TIMEOUT_THRESHOLD:
            timeout_min = BAD_WORD_TIMEOUT_MINUTES
            already_timed_out = member.is_timed_out()
        elif category != "PROFANITY" and total == 2:
            timeout_min = 5
        elif category != "PROFANITY" and total >= 3:
            timeout_min = 60
        timed = False
        if timeout_min and not already_timed_out:
            try:
                await member.timeout(datetime.timedelta(minutes=timeout_min), reason=f"AutoMod: {reason}")
                timed = True
            except discord.Forbidden as exc:
                print(f"[AutoMod Timeout] Missing permission for {member.id}: {exc!r}")
            except discord.HTTPException as exc:
                print(f"[AutoMod Timeout] Failed for {member.id}: {exc!r}")

        label = (
            f"{BAD_WORD_TIMEOUT_MINUTES} minutes"
            if category == "PROFANITY"
            else ("5 minutes" if timeout_min == 5 else "1 hour")
        )
        if category == "PROFANITY":
            if timed:
                tail = (
                    f"⏳ **Bad-word violation {profanity_count}** — timed out for **{label}**. "
                    "If this is a mistake, use `/appeal` once it ends."
                )
                punishment = f"Timeout {label}"
            elif already_timed_out:
                tail = (
                    f"⚠️ **Bad-word violation {profanity_count}/{BAD_WORD_TIMEOUT_THRESHOLD}** — "
                    "no additional timeout was applied because you are already timed out."
                )
                punishment = "Already timed out"
            else:
                tail = (
                    f"⚠️ **Bad-word violation {profanity_count}/{BAD_WORD_TIMEOUT_THRESHOLD}** — "
                    f"{BAD_WORD_TIMEOUT_MINUTES} minutes timeout at {BAD_WORD_TIMEOUT_THRESHOLD} violations."
                )
                punishment = "Warning only"
        elif total >= 4:
            tail = "🔨 **Strike 4/4** — " + (f"timed out for **{label}** and " if timed else "") + "staff were notified to review your case."
            punishment = (f"Timeout {label} + " if timed else "") + "staff ban review"
        elif timed:
            tail = f"⏳ **Strike {total}/4** — timed out for **{label}**. If this is a mistake, use `/appeal` once it ends."
            punishment = f"Timeout {label}"
        else:
            tail = f"⚠️ **Warning** — strike {total}/4."
            punishment = "Warning only"

        text = f"{notice}\n{tail}" if notice else tail
        try:
            if delete:
                await message.channel.send(text, delete_after=15)
            else:
                await message.reply(text, delete_after=20)
        except discord.Forbidden as exc:
            print(f"[AutoMod Notice] Missing permission in channel {message.channel.id}: {exc!r}")
        except discord.HTTPException as exc:
            print(f"[AutoMod Notice] Failed in channel {message.channel.id}: {exc!r}")

        preview = discord.utils.escape_mentions(message.content[:200].replace("`", "'"))
        summary = (
            f"### 🤖 ━━〔 AUTOMOD LOG 〕━━ 🤖\n"
            f"▸ **User:** {member.mention} (`{member.id}`)\n"
            f"▸ **Category:** `{category}`\n"
            f"▸ **Reason:** {discord.utils.escape_mentions(reason)}\n"
            f"▸ **Strikes:** `{total}` • **Punishment:** {punishment}\n"
            f"▸ **Channel:** {message.channel.mention}\n"
            f"▸ **Content:** `{preview}`"
        )
        if total >= 4 and category != "PROFANITY":
            summary += "\n▸ 🔨 **4+ strikes — staff decision needed (use the Ban button if justified).**"
        if auto_flagged:
            summary += "\n▸ 🚨 **Auto-flagged as scammer** (repeated scam violations) — shown on the website verifier."
        await self._post_mod_log(guild, summary, member.id, reason, strike_id, 0xEF476F, "automod")

    async def _handle_ask_channel(self, message: discord.Message):
        content = message.content.strip()
        if len(content) < 3:
            return
        if not is_staff_or_mm(message.author, message.guild):
            if contains_link(content) or find_bad_word(content):
                return
        now = time.time()
        if now - _ask_cooldown.get(message.author.id, 0) < ASK_COOLDOWN_SECONDS:
            return
        _ask_cooldown[message.author.id] = now
        async with message.channel.typing():
            answer = await groq_answer(content, message.guild)
        try:
            await message.reply(
                answer,
                mention_author=True,
                allowed_mentions=discord.AllowedMentions(users=[message.author], roles=False, everyone=False),
            )
        except Exception:
            pass

    def _spam_reason(self, message: discord.Message):
        now = time.time()
        user_id = message.author.id
        content = re.sub(r"\s+", " ", message.content.casefold()).strip()
        history = [
            item for item in self._message_history.get(user_id, [])
            if now - item[0] <= 15
        ]
        history.append((now, content[:300]))
        self._message_history[user_id] = history[-12:]

        if message.mention_everyone or len(message.mentions) + len(message.role_mentions) >= 5:
            reason = "Excessive user/role mentions"
        elif content and len(content) >= 3 and sum(item[1] == content[:300] for item in history) >= 3:
            reason = "Repeated message spam"
        elif len(history) >= 6 and now - history[0][0] <= 8:
            reason = "Rapid message flooding"
        else:
            emoji_count = len(re.findall(r"<a?:[A-Za-z0-9_]{2,32}:\d{17,20}>", message.content))
            emoji_count += len(re.findall(r"[\U0001F300-\U0001FAFF]", message.content))
            reason = "Excessive emoji spam" if emoji_count >= 12 else None

        if not reason or now - self._spam_action_cooldown.get(user_id, 0) < 15:
            return None
        self._spam_action_cooldown[user_id] = now
        return reason

    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        if message.channel.id == ASK_CHANNEL_ID:
            asyncio.create_task(self._handle_ask_channel(message))

        data = load_data()
        settings = data.get("settings", {})
        if not settings.get("automod", True):
            return
        if is_staff_or_mm(message.author, message.guild):
            return
        if is_automod_exempt_channel(message.channel, data, message.author):
            return
        content = message.content.replace("’", "'").strip()
        if not content:
            return
        m = message.author.mention

        if contains_link(content):
            return await self._violation(
                message, "LINK", "Posted a link", 1,
                f"🔗 {m} **Links are not allowed here.** Your message was removed — please send it again without the link.",
            )

        if find_bad_word(content):
            return await self._bad_word_violation(message, "Bad word detected")

        spam_reason = self._spam_reason(message)
        if spam_reason:
            return await self._violation(
                message, "SPAM", spam_reason, 1,
                f"🚫 {m} Message removed: spam and excessive mentions are not allowed.",
            )

        if matches_any(SCAM_PHRASE_PATTERNS, content):
            return await self._violation(
                message, "SCAM", "Scam / phishing phrase", 2,
                f"🛡️ {m} Message removed: scam or phishing content is not allowed.",
            )

        if matches_any(FAKE_MM_PATTERNS, content):
            return await self._violation(
                message, "FAKE_MM", "Pretending to be a Middleman / telling others to go first", 2,
                f"🛡️ {m} Message removed: only **Verified Middlemen** can act as a middleman. Always use an official ticket!",
            )

        if matches_any(REMINDER_PATTERNS, content):
            return await self._reminder(message)

        if AUTOMOD_AI_ENABLED and message.channel.id != ASK_CHANNEL_ID:
            now = time.time()
            if now - self._automod_cooldown.get(message.author.id, 0) < 3:
                return
            self._automod_cooldown[message.author.id] = now
            verdict = await groq_automod_check(content)
            act, cat, reason = verdict["action"], verdict["category"], verdict["reason"]
            if act == "ALLOW":
                return
            if cat == "PROFANITY":
                await self._bad_word_violation(message, f"AI: {reason}")
            elif cat == "SCAM":
                await self._violation(message, "SCAM", f"AI: {reason}", 2, f"🛡️ {m} Message removed: scam or phishing content is not allowed.")
            elif cat == "FAKE_MM":
                await self._violation(message, "FAKE_MM", f"AI: {reason}", 2, f"🛡️ {m} Message removed: only **Verified Middlemen** can act as a middleman. Always use an official ticket!")
            elif cat == "DM_BAIT":
                await self._reminder(message)
            elif cat == "FAKE_VOUCH":
                await self._log_vouch_claim(message, f"AI: {reason}")
            else:
                await self._violation(
                    message, "OTHER", f"AI: {reason}", 2 if act == "DELETE_TIMEOUT" else 1,
                    f"🛡️ {m} Message removed by **DealDeck AI AutoMod**: `{reason}`",
                )

    @tasks.loop(minutes=10)
    async def daily_summary_task(self):
        if not self.guilds:
            return
        guild = self.guilds[0]
        data = load_data()
        today = datetime.date.today().isoformat()
        st = data.get("automod_stats") or {}
        if not st.get("date"):
            data["automod_stats"] = new_stats(today)
            save_data(data)
            return
        if st["date"] == today:
            return
        log_ch = get_mod_log_channel(guild)
        if log_ch and st.get("actions", 0) > 0:
            reasons = sorted(st.get("reasons", {}).items(), key=lambda x: x[1], reverse=True)[:5]
            users = sorted(st.get("users", {}).items(), key=lambda x: x[1], reverse=True)[:3]
            reason_lines = "\n".join(f"▸ `{k}` — **{v}**" for k, v in reasons) or "▸ None"
            user_lines = "\n".join(f"▸ <@{uid}> — **{n}** actions" for uid, n in users) or "▸ None"
            card = ui.LayoutView(timeout=None)
            card.add_item(
                ui.Container(
                    ui.TextDisplay(
                        f"## 📊 ━━〔 DAILY AUTOMOD SUMMARY 〕━━ 📊\n-# {st['date']}\n"
                        f"▸ **Total AutoMod actions:** `{st.get('actions', 0)}`\n\n"
                        f"### Top reasons\n{reason_lines}\n\n### Most flagged users\n{user_lines}"
                    ),
                    accent_colour=0x4CC9F0,
                )
            )
            try:
                await log_ch.send(view=card)
            except Exception:
                pass
        data = load_data()
        data["automod_stats"] = new_stats(today)
        save_data(data)

    @daily_summary_task.before_loop
    async def before_daily_summary(self):
        await self.wait_until_ready()

    @tasks.loop(hours=1)
    async def value_alert_task(self):
        data = load_data()
        history = data.setdefault("value_history", [])
        cutoff = int(time.time()) - VALUE_HISTORY_RETENTION_SECONDS
        retained_history = [row for row in history if int(row.get("ts", 0)) >= cutoff]
        history_pruned = len(retained_history) != len(history)
        if history_pruned:
            data["value_history"] = retained_history
            save_data(data)
        watches = data.get("value_watches", [])
        if not watches:
            return

        grouped_watches = {}
        for watch in watches:
            game = watch.get("game")
            query = watch.get("item", "")
            query_key = watch.get("query_key") or _normalize_game_text(query)
            if not game or not query_key:
                continue
            grouped_watches.setdefault((game, query_key), []).append(watch)

        now = int(time.time())
        alerts_by_user = {}
        for (game, query_key), group in grouped_watches.items():
            query = group[0].get("item", "")
            records, note, game_slug = await traderie_lookup_records(query, game)
            if not records:
                print(f"[Value Alerts] Lookup failed for {game}/{query}: {note}")
                continue
            data = load_data()
            current_group = [
                watch for watch in data.get("value_watches", [])
                if watch.get("game") == game
                and (watch.get("query_key") or _normalize_game_text(watch.get("item", ""))) == query_key
            ]
            if not current_group:
                continue
            _record_value_history(data, game_slug, query, records, now)
            current_values = _value_snapshot_map(records[0])
            if not current_values:
                continue
            for watch in current_group:
                previous_values = watch.get("last_values") or {}
                awaiting_initial_value = not previous_values and watch.get("awaiting_initial_value")
                if awaiting_initial_value:
                    changes = [
                        f"{value['variant']} is now {_format_value_number(value['value'])}"
                        for value in list(current_values.values())[:5]
                    ]
                else:
                    changes = _changed_value_lines(previous_values, current_values)
                watch["last_values"] = current_values
                watch["last_checked"] = now
                watch["awaiting_initial_value"] = False
                if changes:
                    user_id = str(watch["user_id"])
                    alert = (
                        f"**{records[0]['name']}** ({game}) "
                        f"{'has a value now' if awaiting_initial_value else 'changed'}:\n"
                        + "\n".join(f"• {line}" for line in changes[:5])
                        + f"\nChecked <t:{now}:f> • Traderie: <https://traderie.com/{game}>"
                    )
                    alerts_by_user.setdefault(user_id, []).append(alert)
            save_data(data)
            await asyncio.sleep(0.5)

        for user_id, alerts in alerts_by_user.items():
            try:
                user = self.get_user(int(user_id)) or await self.fetch_user(int(user_id))
                alert_text = (
                    "🔔 **Traderie value update**\n"
                    + "\n\n".join(alerts[:10])
                    + "\n\nValues are community references, not guaranteed trade prices."
                )
                await user.send(alert_text[:1900])
            except discord.Forbidden as exc:
                print(f"[Value Alerts] Could not DM user {user_id}: {exc!r}")
            except discord.NotFound as exc:
                print(f"[Value Alerts] User {user_id} was not found: {exc!r}")
            except discord.HTTPException as exc:
                print(f"[Value Alerts] Failed to DM user {user_id}: {exc!r}")

    @value_alert_task.before_loop
    async def before_value_alerts(self):
        await self.wait_until_ready()

    async def start_web_server(self):
        if not WEB_ENABLED or self._web_started:
            return
        app = web.Application()
        for route in (
            "/", "/bot", "/team", "/features", "/order-book", "/values",
            "/website-trades",
            "/post-trade", "/insurance", "/rules", "/faq",
        ):
            app.router.add_get(route, self.handle_index)
        app.router.add_get("/api/server-data", self.handle_server_data)
        app.router.add_get("/api/auth/status", self.handle_auth_status)
        app.router.add_get("/api/roblox/profile", self.handle_roblox_profile)
        app.router.add_get("/api/values", self.handle_website_value_lookup)
        app.router.add_post("/api/value-quote", self.handle_website_value_quote)
        app.router.add_post("/api/website-trades", self.handle_website_trade)
        app.router.add_delete("/api/website-trades/{trade_id}", self.handle_delete_website_trade)
        app.router.add_post("/api/auth/logout", self.handle_auth_logout)
        app.router.add_get("/auth/discord", self.handle_discord_oauth_start)
        app.router.add_get("/auth/discord/callback", self.handle_discord_oauth_callback)
        runner = web.AppRunner(app)
        await runner.setup()
        try:
            await web.TCPSite(runner, "0.0.0.0", WEB_PORT).start()
            self._web_runner = runner
            self._web_started = True
        except OSError as e:
            print(f"[Web Error] Could not start website on port {WEB_PORT}: {e}")
            try:
                await runner.cleanup()
            except Exception:
                pass

    async def handle_index(self, request):
        invite_literal = json.dumps(DISCORD_INVITE)
        api_base_literal = json.dumps(API_BASE_URL)
        src_file = EXTERNAL_HTML_FILE if EXTERNAL_HTML_FILE.exists() else (FALLBACK_HTML_FILE if FALLBACK_HTML_FILE.exists() else None)
        if src_file:
            raw = src_file.read_text(encoding="utf-8")
            html = raw.replace(
                'const DISCORD_INVITE = "https://discord.gg/YOUR_INVITE_CODE";',
                f"const DISCORD_INVITE = {invite_literal};",
            ).replace(
                'const API_BASE_URL = "";',
                f"const API_BASE_URL = {api_base_literal};",
            )
        else:
            html = (
                INDEX_HTML.replace("__DISCORD_INVITE__", invite_literal)
                .replace("__API_BASE_URL__", api_base_literal)
            )
        return web.Response(text=html, content_type="text/html")

    def _web_session(self, request):
        token = request.cookies.get("dealdeck_session")
        session = self._web_sessions.get(token) if token else None
        if not session:
            return None, None
        if session.get("expires_at", 0) <= time.time():
            self._web_sessions.pop(token, None)
            return None, None
        return token, session

    def _oauth_redirect(self, result: str, session_token: str = None):
        base_url = SITE_BASE_URL or _site_origin()
        if not base_url:
            return web.Response(text="Website OAuth is not configured.", status=503)
        secure_cookie = _site_origin().startswith("https://")
        response = web.HTTPFound(f"{base_url}/post-trade?auth={result}")
        response.del_cookie(
            "dealdeck_oauth_state",
            path="/",
            secure=secure_cookie,
            httponly=True,
            samesite="Lax",
        )
        if session_token:
            response.set_cookie(
                "dealdeck_session",
                session_token,
                max_age=WEB_SESSION_TTL,
                path="/",
                secure=secure_cookie,
                httponly=True,
                samesite="Lax",
            )
        return response

    async def handle_discord_oauth_start(self, request):
        if not _oauth_is_configured():
            return web.json_response(
                {"error": "Discord sign-in is not configured on this website."},
                status=503,
            )
        origin = request.headers.get("Origin")
        if origin and origin != _site_origin():
            return web.json_response({"error": "Invalid request origin."}, status=403)

        now = time.time()
        self._web_oauth_states = {
            state: expiry
            for state, expiry in self._web_oauth_states.items()
            if expiry > now
        }
        state = secrets.token_urlsafe(32)
        self._web_oauth_states[state] = now + 600
        query = urllib.parse.urlencode({
            "client_id": DISCORD_OAUTH_CLIENT_ID,
            "redirect_uri": DISCORD_OAUTH_REDIRECT_URI,
            "response_type": "code",
            "scope": "identify",
            "state": state,
        })
        response = web.HTTPFound(f"https://discord.com/oauth2/authorize?{query}")
        response.set_cookie(
            "dealdeck_oauth_state",
            state,
            max_age=600,
            path="/",
            secure=_site_origin().startswith("https://"),
            httponly=True,
            samesite="Lax",
        )
        return response

    async def handle_discord_oauth_callback(self, request):
        state = request.query.get("state", "")
        cookie_state = request.cookies.get("dealdeck_oauth_state", "")
        expires_at = self._web_oauth_states.pop(state, 0) if state else 0
        if (
            request.query.get("error")
            or not state
            or not cookie_state
            or not secrets.compare_digest(state, cookie_state)
            or expires_at <= time.time()
        ):
            return self._oauth_redirect("failed")

        code = request.query.get("code", "")
        if not code or not _oauth_is_configured():
            return self._oauth_redirect("failed")

        timeout = aiohttp.ClientTimeout(total=10)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    "https://discord.com/api/oauth2/token",
                    data={
                        "client_id": DISCORD_OAUTH_CLIENT_ID,
                        "client_secret": DISCORD_OAUTH_CLIENT_SECRET,
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": DISCORD_OAUTH_REDIRECT_URI,
                    },
                    headers={"Accept": "application/json"},
                ) as response:
                    if response.status != 200:
                        print(f"[Website OAuth] Token exchange returned HTTP {response.status}")
                        return self._oauth_redirect("failed")
                    token_payload = await response.json(content_type=None)
                access_token = token_payload.get("access_token") if isinstance(token_payload, dict) else None
                if not access_token:
                    print("[Website OAuth] Token exchange returned no access token")
                    return self._oauth_redirect("failed")

                async with session.get(
                    "https://discord.com/api/users/@me",
                    headers={"Authorization": f"Bearer {access_token}"},
                ) as response:
                    if response.status != 200:
                        print(f"[Website OAuth] User lookup returned HTTP {response.status}")
                        return self._oauth_redirect("failed")
                    user_payload = await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as exc:
            print(f"[Website OAuth] Discord request failed: {exc!r}")
            return self._oauth_redirect("failed")

        try:
            user_id = int(user_payload.get("id"))
        except (AttributeError, TypeError, ValueError):
            return self._oauth_redirect("failed")

        guild = self.guilds[0] if self.guilds else None
        if not guild:
            return self._oauth_redirect("failed")
        member = guild.get_member(user_id)
        if not member:
            try:
                member = await guild.fetch_member(user_id)
            except discord.NotFound:
                return self._oauth_redirect("not-member")
            except (discord.Forbidden, discord.HTTPException) as exc:
                print(f"[Website OAuth] Could not verify guild membership for {user_id}: {exc!r}")
                return self._oauth_redirect("failed")

        now = time.time()
        self._web_sessions = {
            token: data
            for token, data in self._web_sessions.items()
            if data.get("expires_at", 0) > now
        }
        session_token = secrets.token_urlsafe(32)
        self._web_sessions[session_token] = {
            "user_id": user_id,
            "display_name": member.display_name[:80],
            "avatar_url": member.display_avatar.url,
            "expires_at": now + WEB_SESSION_TTL,
        }
        return self._oauth_redirect("success", session_token)

    async def handle_auth_status(self, request):
        _, session = self._web_session(request)
        user = None
        if session:
            user = {
                "id": str(session["user_id"]),
                "display_name": session.get("display_name", "Discord member"),
                "avatar_url": session.get("avatar_url"),
            }
        return web.json_response({
            "enabled": _oauth_is_configured(),
            "authenticated": bool(session),
            "user": user,
        })

    async def handle_auth_logout(self, request):
        if request.headers.get("Origin") != _site_origin():
            return web.json_response({"error": "Invalid request origin."}, status=403)
        token, _ = self._web_session(request)
        if token:
            self._web_sessions.pop(token, None)
        response = web.json_response({"ok": True})
        response.del_cookie(
            "dealdeck_session",
            path="/",
            secure=_site_origin().startswith("https://"),
            httponly=True,
            samesite="Lax",
        )
        return response

    async def handle_roblox_profile(self, request):
        profile, error = await roblox_profile_lookup(request.query.get("username", ""))
        if not profile:
            status = 404 if error == "Roblox username was not found." else 400
            if "busy" in error.lower() or "failed" in error.lower():
                status = 503
            return web.json_response({"error": error}, status=status)
        return web.json_response({"profile": profile})

    async def _website_value_record(self, game: str, item_query: str):
        cache_key = (game, item_query.casefold())
        now = time.monotonic()
        cached = _website_value_cache.get(cache_key)
        if cached and now - cached[0] < WEBSITE_VALUE_CACHE_TTL:
            return cached[1], None

        records, note, resolved_game = await traderie_lookup_records(item_query, game)
        if not records:
            print(f"[Website Values] Lookup failed for {game}/{item_query}: {note}")
            return None, "No current value was found. Check the game and item name."

        item = records[0]
        value_record = {
            "game": resolved_game or game,
            "item": item["name"],
            "type": item.get("type", ""),
            "image": _safe_embed_image_url(item.get("image", "")),
            "values": item.get("values", []),
        }
        if len(_website_value_cache) >= 500:
            oldest_key = min(_website_value_cache, key=lambda key: _website_value_cache[key][0])
            _website_value_cache.pop(oldest_key, None)
        _website_value_cache[cache_key] = (now, value_record)
        return value_record, None

    async def handle_website_value_lookup(self, request):
        game = request.query.get("game", "").strip().lower()
        item_query = request.query.get("item", "").strip()[:100]
        if game not in TRADERIE_GAMES or not item_query:
            return web.json_response(
                {"error": "Choose a supported game and enter an item name."},
                status=400,
            )

        record, error = await self._website_value_record(game, item_query)
        if not record:
            return web.json_response(
                {"error": error},
                status=404,
            )

        payload = {
            "game": record["game"],
            "item": record["item"],
            "image": record["image"],
            "values": [
                {
                    "variant": value["variant"],
                    "value": value["value"],
                    "type": value["type"],
                }
                for value in _display_traderie_values(record, limit=12)
            ],
        }
        return web.json_response(payload)

    async def handle_website_value_quote(self, request):
        if request.headers.get("Origin") != _site_origin():
            return web.json_response({"error": "Invalid request origin."}, status=403)
        if request.content_type != "application/json":
            return web.json_response({"error": "Expected a JSON request."}, status=400)
        try:
            payload = await request.json()
        except (json.JSONDecodeError, web.HTTPBadRequest):
            return web.json_response({"error": "The value calculation data is invalid."}, status=400)
        if not isinstance(payload, dict):
            return web.json_response({"error": "The value calculation data is invalid."}, status=400)

        game = str(payload.get("game", "")).strip().lower()
        offering_text = str(payload.get("offering", "")).strip()
        looking_for_text = str(payload.get("looking_for", "")).strip()
        if (
            game not in TRADERIE_GAMES
            or len(offering_text) > 1000
            or len(looking_for_text) > 1000
        ):
            return web.json_response({"error": "Choose a supported game and enter valid trade items."}, status=400)

        offering_items = _parse_trade_items(offering_text)
        looking_for_items = _parse_trade_items(looking_for_text)
        if (
            (offering_text and not offering_items)
            or (looking_for_text and not looking_for_items)
            or len(offering_items) > 10
            or len(looking_for_items) > 10
        ):
            return web.json_response(
                {"error": "Enter up to 10 items per side, one per line. Use 2x Item for duplicates."},
                status=400,
            )

        semaphore = asyncio.Semaphore(4)

        async def quote_side(items):
            async def lookup(item):
                async with semaphore:
                    return await self._website_value_record(game, item["name"])

            lookups = await asyncio.gather(*(lookup(item) for item in items))
            results = []
            total = 0
            complete = bool(items)
            for item, (record, error) in zip(items, lookups):
                requested_variant = item.get("variant") or _requested_traderie_variant(item["name"])
                selected = _select_trade_variant(record, requested_variant or None) if record else None
                available_variants = [
                    {"variant": value["variant"], "value": value["value"]}
                    for value in (record or {}).get("values", [])[:20]
                ]
                if not record:
                    item_error = error or "No current value was found."
                elif not record.get("values"):
                    complete = False
                    item_error = "No current value was found."
                elif not selected:
                    complete = False
                    item_error = (
                        "That variant was not found. Choose one of the listed variants."
                        if requested_variant
                        else "Specify a variant to calculate this item."
                    )
                else:
                    item_error = ""
                    total += selected["value"] * item["quantity"]
                if not selected:
                    complete = False
                results.append({
                    "query": item["name"],
                    "item": record["item"] if record else item["name"],
                    "quantity": item["quantity"],
                    "variant": selected["variant"] if selected else "",
                    "unit_value": selected["value"] if selected else None,
                    "line_total": selected["value"] * item["quantity"] if selected else None,
                    "error": item_error,
                    "available_variants": available_variants,
                })
            return {
                "items": results,
                "complete": complete,
                "total": total if complete else None,
            }

        offering = await quote_side(offering_items)
        looking_for = await quote_side(looking_for_items)
        difference = None
        if offering["complete"] and looking_for["complete"]:
            difference = offering["total"] - looking_for["total"]
        return web.json_response({
            "game": TRADERIE_GAMES[game][0],
            "offering": offering,
            "looking_for": looking_for,
            "difference": difference,
        })

    async def handle_website_trade(self, request):
        if request.headers.get("Origin") != _site_origin():
            return web.json_response({"error": "Invalid request origin."}, status=403)

        session_token, web_session = self._web_session(request)
        if not web_session:
            return web.json_response({"error": "Sign in with Discord before posting."}, status=401)

        if request.content_type != "application/json":
            return web.json_response({"error": "Expected a JSON request."}, status=400)
        try:
            payload = await request.json()
        except (json.JSONDecodeError, web.HTTPBadRequest):
            return web.json_response({"error": "The trade form data is invalid."}, status=400)
        if not isinstance(payload, dict):
            return web.json_response({"error": "The trade form data is invalid."}, status=400)

        game = str(payload.get("game", "")).strip().lower()
        offering = str(payload.get("offering", "")).strip()
        looking_for = str(payload.get("looking_for", "")).strip()
        notes = str(payload.get("notes", "")).strip()
        roblox_username = str(payload.get("roblox_username", "")).strip()
        if (
            game not in TRADERIE_GAMES
            or not offering
            or len(offering) > 1000
            or not looking_for
            or len(looking_for) > 1000
            or len(notes) > 300
            or not _valid_roblox_username(roblox_username)
        ):
            return web.json_response({"error": "Check the game, trade details, and Roblox username."}, status=400)

        now = time.time()
        user_id = int(web_session["user_id"])
        if now - self._web_trade_cooldowns.get(user_id, 0) < WEB_TRADE_COOLDOWN_SECONDS:
            return web.json_response({"error": "Please wait before posting another listing."}, status=429)

        guild = self.guilds[0] if self.guilds else None
        if not guild:
            return web.json_response({"error": "The Discord server is currently unavailable."}, status=503)
        member = guild.get_member(user_id)
        if not member:
            try:
                member = await guild.fetch_member(user_id)
            except discord.NotFound:
                self._web_sessions.pop(session_token, None)
                return web.json_response({"error": "Your Discord account is no longer in the server."}, status=401)
            except (discord.Forbidden, discord.HTTPException) as exc:
                print(f"[Website Orders] Could not verify guild membership for {user_id}: {exc!r}")
                return web.json_response({"error": "Could not verify your Discord membership."}, status=503)

        profile, profile_error = await roblox_profile_lookup(roblox_username)
        if not profile:
            return web.json_response({"error": profile_error}, status=400)

        game_label = TRADERIE_GAMES[game][0]
        async with self._web_trade_lock:
            now = time.time()
            if now - self._web_trade_cooldowns.get(user_id, 0) < WEB_TRADE_COOLDOWN_SECONDS:
                return web.json_response({"error": "Please wait before posting another listing."}, status=429)
            data = load_data()
            active_trades = [
                trade for trade in data.get("website_trades", [])
                if trade.get("status") == "active" and trade.get("poster_id") == user_id
            ]
            if len(active_trades) >= WEB_MAX_ACTIVE_TRADES:
                return web.json_response({"error": "You already have the maximum number of active website trades."}, status=409)
            data["website_trade_counter"] = int(data.get("website_trade_counter", 0)) + 1
            trade_id = data["website_trade_counter"]
            trade = {
                "id": trade_id,
                "poster_id": user_id,
                "poster_name": member.display_name,
                "discord_avatar_url": member.display_avatar.url,
                "status": "active",
                "game": game,
                "game_label": game_label,
                "offering": offering,
                "looking_for": looking_for,
                "notes": notes,
                "roblox_username": profile["username"],
                "roblox_display_name": profile["display_name"],
                "roblox_user_id": profile["user_id"],
                "roblox_profile_url": profile["profile_url"],
                "roblox_avatar_url": profile["avatar_url"],
                "created_at": int(now),
            }
            data.setdefault("website_trades", []).append(trade)
            save_data(data)
            self._web_trade_cooldowns[user_id] = now
            web_cache_invalidate()

        return web.json_response(
            {"ok": True, "trade_id": trade_id},
            status=201,
        )

    async def handle_delete_website_trade(self, request):
        if request.headers.get("Origin") != _site_origin():
            return web.json_response({"error": "Invalid request origin."}, status=403)
        _, web_session = self._web_session(request)
        if not web_session:
            return web.json_response({"error": "Sign in with Discord before managing trades."}, status=401)
        try:
            trade_id = int(request.match_info["trade_id"])
        except (KeyError, TypeError, ValueError):
            return web.json_response({"error": "Invalid trade ID."}, status=400)

        user_id = int(web_session["user_id"])
        async with self._web_trade_lock:
            data = load_data()
            trades = data.setdefault("website_trades", [])
            index = next(
                (
                    i for i, trade in enumerate(trades)
                    if str(trade.get("id")) == str(trade_id)
                    and str(trade.get("poster_id")) == str(user_id)
                    and trade.get("status") == "active"
                ),
                None,
            )
            if index is None:
                return web.json_response({"error": "Trade not found."}, status=404)
            trades.pop(index)
            save_data(data)
            web_cache_invalidate()
        return web.json_response({"ok": True})

    async def handle_server_data(self, request):
        cors = {"Access-Control-Allow-Origin": "*"}
        now = time.time()
        if self._web_cache["payload"] and (now - self._web_cache["ts"] < 15):
            return web.json_response(self._web_cache["payload"], headers=cors)

        guild = self.get_guild(SERVER_GUILD_ID)
        if not guild:
            return web.json_response(
                {"error": f"Bot is not connected to DealDeck server {SERVER_GUILD_ID} yet."},
                status=503,
                headers=cors,
            )

        try:
            fg = await self.fetch_guild(guild.id, with_counts=True)
            approx_members = fg.approximate_member_count or guild.member_count
            approx_online = fg.approximate_presence_count or sum(1 for m in guild.members if m.status != discord.Status.offline)
        except Exception:
            approx_members = guild.member_count
            approx_online = sum(1 for m in guild.members if m.status != discord.Status.offline)

        data = load_data()
        duty_list = data.get("mm_duty", [])

        team, seen_ids = [], set()
        for rid in TEAM_ROLE_IDS:
            role = guild.get_role(rid)
            if not role:
                continue
            for m in role.members:
                if m.bot or m.id in seen_ids:
                    continue
                seen_ids.add(m.id)
                team.append({
                    "id": str(m.id), "display_name": m.display_name, "username": m.name,
                    "avatar_url": m.display_avatar.url, "role_name": role.name,
                    "role_color": f"#{role.color.value:06x}" if role.color.value else "#FFD166",
                    "status": str(m.status), "is_owner": m.id == guild.owner_id, "on_duty": m.id in duty_list,
                })

        bot_member = guild.get_member(BOT_TARGET_ID)
        if not bot_member:
            br = guild.get_role(BOT_TARGET_ID)
            if br and br.members:
                bot_member = br.members[0]
        if not bot_member:
            bot_member = guild.me

        bot_banner_url = None
        if bot_member:
            try:
                fb = await self.fetch_user(bot_member.id)
                if fb.banner:
                    bot_banner_url = fb.banner.url
            except Exception:
                pass

        stored_orders = list(data.get("orders", {}).values())
        known_msg_ids = {o.get("message_id") for o in stored_orders}
        orders = [
            {
                "id": o.get("id"),
                "type": o.get("type", "buy"),
                "tag": o.get("tag", "🟢 Buying"),
                "title": o.get("title", "Trade listing"),
                "desc": o.get("desc", ""),
                "game": o.get("game"),
                "poster_name": o.get("poster_name"),
                "roblox_username": o.get("roblox_username"),
                "roblox_display_name": o.get("roblox_display_name"),
                "roblox_profile_url": o.get("roblox_profile_url"),
                "roblox_avatar_url": o.get("roblox_avatar_url"),
                "jump_url": o.get("jump_url"),
            }
            for o in reversed(stored_orders)
        ][:10]
        for ch in guild.forums:
            if "order" in ch.name.lower():
                for th in list(ch.threads)[:6]:
                    if th.archived or "read first" in th.name.lower() or th.id in known_msg_ids:
                        continue
                    is_sell = "[sell" in th.name.lower() or any("sell" in t.name.lower() for t in th.applied_tags)
                    orders.append({
                        "type": "sell" if is_sell else "buy",
                        "tag": "🔵 Selling" if is_sell else "🟢 Buying",
                        "title": th.name,
                        "desc": f"Posted by {th.owner.display_name if th.owner else 'Trader'}",
                    })

        users_lookup = {
            uid: {"points": info.get("points", 0), "mm_trades": info.get("mm_trades", 0), "streak": info.get("streak", 0), "tier": get_trust_tier(info.get("points", 0))[0]}
            for uid, info in data.get("users", {}).items()
        }

        total_trades = sum(u.get("trades", 0) for u in data.get("users", {}).values()) // 2
        sorted_lb = sorted(data.get("users", {}).items(), key=lambda x: x[1].get("points", 0), reverse=True)[:6]
        lb_out = []
        for uid, info in sorted_lb:
            if info.get("points", 0) <= 0:
                continue
            mem = guild.get_member(int(uid))
            lb_out.append({
                "name": mem.display_name if mem else f"Trader {uid[-4:]}",
                "points": info.get("points", 0), "mm_trades": info.get("mm_trades", 0),
                "streak": info.get("streak", 0), "tier": get_trust_tier(info.get("points", 0))[0],
            })

        recent_trades = [
            {
                "text": f"✅ {v.get('summary', 'Trade')} — verified by {v.get('mm', 'MM')}",
                "ago": fmt_ago(v.get("ts")),
            }
            for v in data.get("vouches", [])[:4]
        ]
        vouch_cards = [
            {**v, "text": f"{v.get('summary', 'Verified trade')} (+{v.get('pts', 0)} Trust Pts)", "name": v.get("mm", "Verified MM")}
            for v in data.get("vouches", [])[:12]
        ]
        website_trades = [
            {
                "id": trade.get("id"),
                "poster_id": str(trade.get("poster_id", "")),
                "poster_name": trade.get("poster_name", "Trader"),
                "discord_avatar_url": trade.get("discord_avatar_url"),
                "game": trade.get("game"),
                "game_label": trade.get("game_label", trade.get("game", "Game")),
                "offering": trade.get("offering", ""),
                "looking_for": trade.get("looking_for", ""),
                "notes": trade.get("notes", ""),
                "roblox_username": trade.get("roblox_username", ""),
                "roblox_display_name": trade.get("roblox_display_name", ""),
                "roblox_profile_url": trade.get("roblox_profile_url"),
                "roblox_avatar_url": trade.get("roblox_avatar_url"),
                "created_at": trade.get("created_at"),
            }
            for trade in reversed(data.get("website_trades", []))
            if trade.get("status") == "active"
        ][:50]

        payload = {
            "server": {
                "name": guild.name, "icon_url": guild.icon.url if guild.icon else None,
                "banner_url": guild.banner.url if guild.banner else None,
                "member_count": approx_members, "online_count": approx_online,
                "boost_count": guild.premium_subscription_count, "boost_tier": guild.premium_tier,
                "channel_count": len(guild.channels), "active_tickets": len(data.get("tickets", {})),
            },
            "bot": {
                "id": str(bot_member.id) if bot_member else str(BOT_TARGET_ID),
                "name": bot_member.display_name if bot_member else "DealDeck Bot",
                "avatar_url": bot_member.display_avatar.url if bot_member else None,
                "banner_url": bot_banner_url, "ping_ms": round(self.latency * 1000),
            },
            "team": team, "orders": orders[:12], "vouches": vouch_cards, "recent_trades": recent_trades,
            "website_trades": website_trades,
            "scammers": data.get("scammers", {}), "users_lookup": users_lookup,
            "leaderboard": lb_out, "live_auction": self.live_auction_info, "verified_trades": total_trades,
        }
        self._web_cache = {"ts": now, "payload": payload}
        return web.json_response(payload, headers=cors)


bot = DealDeckBot()


# ===================== SLASH COMMANDS =====================
TRADERIE_GAME_CHOICES = [
    app_commands.Choice(name="Auto-detect", value="auto"),
    app_commands.Choice(name="Murder Mystery 2", value="mm2"),
    app_commands.Choice(name="Adopt Me", value="adoptme"),
    app_commands.Choice(name="Baddies", value="baddies"),
    app_commands.Choice(name="Blade Ball", value="bladeball"),
    app_commands.Choice(name="Pet Simulator 99", value="petsimulator99"),
    app_commands.Choice(name="Anime Adventures", value="animeadventures"),
    app_commands.Choice(name="Other (server values only)", value="other"),
]
TRADERIE_SUPPORTED_CHOICES = TRADERIE_GAME_CHOICES[1:-1]


async def value_item_autocomplete(interaction: discord.Interaction, current: str):
    current = (current or "").strip()[:100]
    search_query = _traderie_search_query(current)
    if len(search_query) < 2:
        return []

    game_input = getattr(getattr(interaction, "namespace", None), "game", "auto")
    game_info = _resolve_traderie_game(game_input, current)
    game_slug = game_info[0] if isinstance(game_info, tuple) else game_info
    records = None
    now = time.monotonic()

    for key, (cached_at, _) in list(_traderie_autocomplete_cache.items()):
        if now - cached_at >= VALUE_AUTOCOMPLETE_CACHE_TTL:
            _traderie_autocomplete_cache.pop(key, None)

    if game_slug:
        cache_key = (game_slug, search_query.casefold())
        cached = _traderie_autocomplete_cache.get(cache_key)
        if cached and now - cached[0] < VALUE_AUTOCOMPLETE_CACHE_TTL:
            records = cached[1]
        else:
            try:
                records, note, _ = await asyncio.wait_for(
                    traderie_lookup_records(search_query, game_slug),
                    timeout=2.5,
                )
            except asyncio.TimeoutError:
                print(f"[Value autocomplete] Traderie search timed out for {game_slug}/{search_query}")
                records = None
                _traderie_autocomplete_cache[cache_key] = (time.monotonic(), [])
            else:
                if not records:
                    print(f"[Value autocomplete] {note}")
                _traderie_autocomplete_cache[cache_key] = (time.monotonic(), records or [])

    if not records:
        records = []
        for (cached_game, _), (cached_at, page_records) in _traderie_catalog_cache.items():
            if now - cached_at >= TRADERIE_CATALOG_CACHE_TTL:
                continue
            if game_slug and cached_game != game_slug:
                continue
            records.extend(
                item for item in page_records
                if search_query.casefold() in item.get("name", "").casefold()
            )

    requested_variant = _requested_traderie_variant(current)
    choices = []
    seen_values = set()

    def add_choice(name: str, value: str):
        value = value[:100]
        if value not in seen_values:
            seen_values.add(value)
            choices.append(app_commands.Choice(name=name[:100], value=value))

    for item in records:
        item_name = item.get("name", "").strip()
        if not item_name:
            continue
        if requested_variant:
            selected = _select_trade_variant(item, requested_variant)
            if selected:
                label = f"{item_name} [{requested_variant.upper()}]"
                add_choice(
                    f"{label} — {_format_value_number(selected['value'])}",
                    label,
                )
        else:
            for variant in ("nfr", "mfr"):
                selected = _select_trade_variant(item, variant)
                if selected:
                    label = f"{item_name} [{variant.upper()}]"
                    add_choice(
                        f"{label} — {_format_value_number(selected['value'])}",
                        label,
                    )
            add_choice(item_name, item_name)
        if len(choices) >= 25:
            break
    return choices[:25]


@bot.tree.command(name="groq_test", description="[Owner] Test the Groq AI connection and show the exact error if it fails")
async def groq_test(interaction: discord.Interaction):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    if not groq_ready():
        return await interaction.followup.send("❌ **No Groq API key is set.** Edit `GROQ_API_KEY` or set the environment variable.", ephemeral=True)
    start = time.time()
    answer, err = await groq_chat(
        [{"role": "user", "content": "Reply with the single word: OK"}],
        max_tokens=200, temperature=0, timeout=20,
    )
    took = round((time.time() - start) * 1000)
    if answer:
        await interaction.followup.send(f"✅ **Groq is working!** Reply: `{answer[:50]}` ({took} ms)", ephemeral=True)
    else:
        await interaction.followup.send(f"❌ **Groq failed.**\n```{(err or 'Unknown error')[:900]}```", ephemeral=True)


value_group = app_commands.Group(name="value", description="Look up and browse item values")


@value_group.command(name="item", description="Look up an item's value and image")
@app_commands.choices(game=TRADERIE_GAME_CHOICES)
@app_commands.autocomplete(item=value_item_autocomplete)
async def value_cmd(interaction: discord.Interaction, item: str, game: str = "auto"):
    if game == "other":
        await interaction.response.defer(ephemeral=True, thinking=True)
        answer = await groq_answer(f"What is the value of {item[:100]}?", interaction.guild, game)
        answer = re.sub(r"\[[^\]]+\]\(https?://[^)]+\)", "", answer)
        answer = re.sub(r"<https?://[^>]+>|https?://\S+", "", answer)
        answer = re.sub(r"\bTraderie\b", "", answer, flags=re.I)
        answer = re.sub(r"\s+", " ", answer).strip()[:3800]
        embed = discord.Embed(
            title=discord.utils.escape_markdown(item[:100]),
            description=answer or "No value was found.",
            color=0x5865F2,
        )
        return await _deliver_value_embed(interaction, embed)

    game_info = _resolve_traderie_game(game, item)
    if not game_info:
        return await interaction.response.send_message(
            embed=_value_error_embed(
                item,
                "Choose a supported game or include the game name in your item search.",
            ),
            ephemeral=True,
        )
    game_slug = game_info[0] if isinstance(game_info, tuple) else game_info
    await interaction.response.defer(ephemeral=True, thinking=True)
    records, note, resolved_game = await traderie_lookup_records(item[:100].strip(), game_slug)
    if not records:
        print(f"[Value Lookup] {note}")
        return await _deliver_value_embed(
            interaction,
            _value_error_embed(item[:100], "No current value was found."),
        )

    data = load_data()
    _record_value_history(data, resolved_game or game_slug, item, records)
    save_data(data)
    await _deliver_value_embed(interaction, _value_lookup_embed(records, item))


@value_group.command(name="list", description="Browse a game's Traderie item values and images")
@app_commands.choices(game=TRADERIE_SUPPORTED_CHOICES)
async def value_list_cmd(interaction: discord.Interaction, game: str):
    await interaction.response.defer(ephemeral=True, thinking=True)
    records, note, game_slug = await traderie_catalog_page(game, 0)
    if records is None:
        print(f"[Value List] {note}")
        return await interaction.followup.send(
            f"Couldn't load the Traderie catalog: {note[:500]}",
            ephemeral=True,
        )
    if not records:
        return await interaction.followup.send(
            f"No catalog items were returned for **{game}**.",
            ephemeral=True,
        )
    view = ValueCatalogView(game_slug or game, records)
    await interaction.followup.send(
        content=view.content(),
        embeds=view.render_embeds(),
        view=view,
        ephemeral=True,
        allowed_mentions=discord.AllowedMentions.none(),
    )


@bot.tree.command(name="allitem", description="Post a game's full item value catalog in a channel")
@app_commands.choices(game=TRADERIE_SUPPORTED_CHOICES)
async def allitem_cmd(interaction: discord.Interaction, game: str, channel: discord.TextChannel):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)

    await interaction.response.defer(ephemeral=True, thinking=True)
    records, note, game_slug = await traderie_catalog_all(game)
    if records is None:
        print(f"[All Items] {note}")
        return await interaction.followup.send(
            f"Couldn't load the full Traderie catalog: {note[:500]}",
            ephemeral=True,
        )
    records = [item for item in records if item.get("values")]
    if not records:
        return await interaction.followup.send(
            f"No items with current values were returned for **{game}**.",
            ephemeral=True,
        )

    game_info = _resolve_traderie_game(game)
    game_label = game_info[1] if isinstance(game_info, tuple) else game
    game_slug = game_slug or game
    source_url = f"https://traderie.com/{game_slug}"
    embeds = [
        _traderie_catalog_item_embed(
            item,
            game_slug,
            f"Traderie • item {index} of {len(records)}",
            all_values=True,
        )
        for index, item in enumerate(records, start=1)
    ]
    try:
        message_batches = _chunk_catalog_embeds(embeds)
    except ValueError as exc:
        print(f"[All Items] Couldn't package {game_slug} catalog: {exc!r}")
        return await interaction.followup.send(
            "Couldn't package this catalog within Discord's embed limits.",
            ephemeral=True,
        )

    posted_items = 0
    for batch in message_batches:
        first_item = posted_items + 1
        last_item = posted_items + len(batch)
        try:
            await channel.send(
                content=(
                    f"**{game_label} item values** · items {first_item}–{last_item} "
                    f"of {len(embeds)} · Traderie: <{source_url}>"
                ),
                embeds=batch,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.Forbidden as exc:
            print(f"[All Items] Missing channel permissions in {channel.id}: {exc!r}")
            return await interaction.followup.send(
                f"Posting stopped after {posted_items} of {len(embeds)} items. "
                "The bot needs permission to send messages and embeds in that channel.",
                ephemeral=True,
            )
        except discord.HTTPException as exc:
            print(f"[All Items] Discord rejected a catalog message in {channel.id}: {exc!r}")
            return await interaction.followup.send(
                f"Posting stopped after {posted_items} of {len(embeds)} items "
                f"(Discord HTTP {exc.status}).",
                ephemeral=True,
            )
        posted_items += len(batch)

    await interaction.followup.send(
        f"Posted all {posted_items} {game_label} catalog items in {channel.mention} "
        f"across {len(message_batches)} messages.",
        ephemeral=True,
    )


@bot.tree.command(name="value_panel", description="Post a button panel for private item value lookups")
async def value_panel_cmd(interaction: discord.Interaction, channel: discord.TextChannel = None):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)

    await interaction.response.defer(ephemeral=True)
    target = channel or interaction.channel
    embed = discord.Embed(
        title="DealDeck Value Checker",
        description=(
            "Click **Check a value**, enter a game and an item (including a variant such as **NFR Turtle**), "
            "and I'll DM you a private embed with the requested value."
        ),
        color=0x5865F2,
    )
    try:
        await target.send(
            embed=embed,
            view=ValueLookupPanel(),
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except discord.Forbidden as exc:
        print(f"[Value Panel] Missing channel permissions in {target.id}: {exc!r}")
        return await interaction.followup.send(
            f"I couldn't post the value panel in {target.mention}. Check the bot's send-message and embed permissions.",
            ephemeral=True,
        )
    except discord.HTTPException as exc:
        print(f"[Value Panel] Discord rejected the panel in {target.id}: {exc!r}")
        return await interaction.followup.send(
            f"Discord couldn't post the value panel (HTTP {exc.status}).",
            ephemeral=True,
        )
    await interaction.followup.send(f"Posted the value checker in {target.mention}.", ephemeral=True)


@bot.tree.command(name="trade_check", description="Compare two sides of a game trade using listed values")
@app_commands.choices(game=TRADERIE_SUPPORTED_CHOICES)
@app_commands.describe(give="Items you are giving; add variants in brackets, e.g. Turtle [NFR]")
@app_commands.describe(get="Items you are receiving; add variants in brackets, e.g. Turtle [MFR]")
async def trade_check_cmd(interaction: discord.Interaction, game: str, give: str, get: str):
    await interaction.response.defer(ephemeral=True, thinking=True)
    answer = await compare_trade_values(
        f"Game: {game}\nGive: {give[:700]}\nGet: {get[:700]}"
    )
    await interaction.followup.send(
        answer[:1900],
        ephemeral=True,
        allowed_mentions=discord.AllowedMentions.none(),
    )


bot.tree.add_command(value_group)


@bot.tree.command(name="traderie_test", description="[Owner] Test the Traderie lookup and show the raw result")
@app_commands.choices(game=TRADERIE_GAME_CHOICES)
async def traderie_test(interaction: discord.Interaction, item: str, game: str = "auto"):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    selected_game = None if game == "auto" else game
    records, note, _ = await traderie_lookup_records(item, selected_game)
    if records:
        text = "\n".join(_format_traderie_records(records))
        await interaction.followup.send(f"✅ **Traderie lookup works.**\n```{text[:900]}```", ephemeral=True)
    else:
        await interaction.followup.send(f"❌ **Traderie lookup returned nothing.**\n```{note[:900]}```", ephemeral=True)


@bot.tree.command(name="value_watch", description="DM me hourly when this Traderie item value changes")
@app_commands.choices(game=TRADERIE_SUPPORTED_CHOICES)
async def value_watch(interaction: discord.Interaction, item: str, game: str):
    item = item.strip()[:80]
    query_key = _normalize_game_text(item)
    if not query_key:
        return await interaction.response.send_message("Enter an item name.", ephemeral=True)

    user_id = str(interaction.user.id)
    data = load_data()
    existing = data.get("value_watches", [])
    if any(w.get("user_id") == user_id and w.get("game") == game and w.get("query_key") == query_key for w in existing):
        return await interaction.response.send_message("You're already watching that item.", ephemeral=True)
    if sum(w.get("user_id") == user_id for w in existing) >= MAX_VALUE_WATCHES_PER_USER:
        return await interaction.response.send_message(
            f"You can have up to {MAX_VALUE_WATCHES_PER_USER} value watches. Remove one with `/value_unwatch` first.",
            ephemeral=True,
        )

    await interaction.response.defer(ephemeral=True, thinking=True)
    records, _, game_slug = await traderie_lookup_records(item, game)
    data = load_data()
    watches = data.setdefault("value_watches", [])
    if any(w.get("user_id") == user_id and w.get("game") == game and w.get("query_key") == query_key for w in watches):
        return await interaction.followup.send("You're already watching that item.", ephemeral=True)
    if sum(w.get("user_id") == user_id for w in watches) >= MAX_VALUE_WATCHES_PER_USER:
        return await interaction.followup.send(
            f"You can have up to {MAX_VALUE_WATCHES_PER_USER} value watches. Remove one with `/value_unwatch` first.",
            ephemeral=True,
        )

    now = int(time.time())
    if records:
        _record_value_history(data, game_slug, item, records, now)
        last_values = _value_snapshot_map(records[0])
    else:
        last_values = {}
    watches.append({
        "user_id": user_id,
        "game": game_slug or game,
        "item": item,
        "query_key": query_key,
        "last_values": last_values,
        "awaiting_initial_value": not bool(records),
        "created_at": now,
        "last_checked": now,
    })
    save_data(data)
    if records:
        await interaction.followup.send(
            f"Watching **{records[0]['name']}** in **{game}**. I'll DM you at most hourly when its listed value changes.",
            ephemeral=True,
        )
    else:
        await interaction.followup.send(
            f"Watch saved for **{item}** in **{game}**. No current value was found; I'll start alerts after a value is available.",
            ephemeral=True,
        )


@bot.tree.command(name="value_unwatch", description="Stop value-change DMs for an item")
@app_commands.choices(game=TRADERIE_SUPPORTED_CHOICES)
async def value_unwatch(interaction: discord.Interaction, item: str, game: str):
    query_key = _normalize_game_text(item)
    user_id = str(interaction.user.id)
    data = load_data()
    watches = data.setdefault("value_watches", [])
    remaining = [
        watch for watch in watches
        if not (
            watch.get("user_id") == user_id
            and watch.get("game") == game
            and watch.get("query_key") == query_key
        )
    ]
    if len(remaining) == len(watches):
        return await interaction.response.send_message("No matching value watch was found.", ephemeral=True)
    data["value_watches"] = remaining
    save_data(data)
    await interaction.response.send_message(f"Stopped watching **{item[:80]}** in **{game}**.", ephemeral=True)


@bot.tree.command(name="value_watches", description="List your Traderie value watches")
async def value_watches(interaction: discord.Interaction):
    user_id = str(interaction.user.id)
    watches = [
        watch for watch in load_data().get("value_watches", [])
        if watch.get("user_id") == user_id
    ]
    if not watches:
        return await interaction.response.send_message("You aren't watching any item values.", ephemeral=True)
    lines = [
        f"• **{watch.get('item', 'Unknown item')}** ({watch.get('game', 'unknown game')})"
        for watch in watches[:MAX_VALUE_WATCHES_PER_USER]
    ]
    await interaction.response.send_message("\n".join(lines), ephemeral=True)


@bot.tree.command(name="value_history", description="Show recent Traderie value history for an item")
@app_commands.choices(game=TRADERIE_SUPPORTED_CHOICES)
async def value_history(interaction: discord.Interaction, item: str, game: str):
    query_key = _normalize_game_text(item)
    if not query_key:
        return await interaction.response.send_message("Enter an item name.", ephemeral=True)
    data = load_data()
    history = data.setdefault("value_history", [])
    cutoff = int(time.time()) - VALUE_HISTORY_RETENTION_SECONDS
    history[:] = [row for row in history if int(row.get("ts", 0)) >= cutoff]
    save_data(data)
    matches = [
        row for row in history
        if row.get("game") == game
        and (
            row.get("query_key") == query_key
            or query_key in _normalize_game_text(row.get("item", ""))
        )
    ]
    matches.sort(key=lambda row: row.get("ts", 0), reverse=True)
    if not matches:
        return await interaction.response.send_message(
            f"No saved values for **{item[:80]}** in **{game}** during the last 90 days.",
            ephemeral=True,
        )
    lines = [
        f"• **{row['item'][:60]}** — {row['variant'][:40]}: `{_format_value_number(row['value'])}` "
        f"({row.get('source', 'Traderie')}, <t:{int(row['ts'])}:f>)"
        for row in matches[:8]
    ]
    await interaction.response.send_message(
        f"**90-day value history — {game} / {item[:80]}**\n"
        + "\n".join(lines)
        + f"\nSource page: <https://traderie.com/{game}>",
        ephemeral=True,
    )


@bot.tree.command(name="panel_mm", description="Send the Components V2 Middleman Ticket Panel")
async def panel_mm(interaction: discord.Interaction, channel: discord.TextChannel = None):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    target = channel or find_channel_by_keyword(guild, "request-mm") or interaction.channel
    icon = guild.icon.url if guild.icon else None

    mm_file = await fetch_image_file(MM_BANNER_URL, "mm_banner.png")
    sent = False
    if mm_file:
        try:
            await target.send(view=MMPanelView(banner_media="attachment://mm_banner.png", guild_icon_url=icon), file=mm_file)
            sent = True
        except discord.HTTPException:
            sent = False
    if not sent:
        try:
            await target.send(view=MMPanelView(banner_media=MM_BANNER_URL, guild_icon_url=icon))
            sent = True
        except discord.HTTPException:
            sent = False
    if not sent:
        await target.send(view=MMPanelView(banner_media=None, guild_icon_url=icon))
    await interaction.followup.send(f"✅ Middleman Panel posted in {target.mention}!", ephemeral=True)


@bot.tree.command(name="panel_roles", description="Send the Self-Roles Panel (Dutch Auctions, Value Alerts, Swap Meets)")
async def panel_roles(interaction: discord.Interaction, channel: discord.TextChannel = None):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    target = channel or find_channel_by_keyword(interaction.guild, "self-role") or interaction.channel
    await target.send(view=SelfRolesView(guild_icon_url=interaction.guild.icon.url if interaction.guild.icon else None))
    await interaction.followup.send(f"✅ Self-Roles Panel posted in {target.mention}!", ephemeral=True)


@bot.tree.command(name="post_order", description="Post a sleek Components V2 Order Card with 1-Click Accept")
async def post_order(interaction: discord.Interaction):
    await interaction.response.send_modal(PostOrderModal())


@bot.tree.command(name="mm_duty", description="[MM/Staff] Toggle your Middleman On-Duty / Off-Duty status")
async def mm_duty(interaction: discord.Interaction):
    if not is_staff_or_mm(interaction.user, interaction.guild):
        return await interaction.response.send_message("❌ Only Middlemen/Staff can use this.", ephemeral=True)
    data = load_data()
    duty = data.setdefault("mm_duty", [])
    if interaction.user.id in duty:
        duty.remove(interaction.user.id)
        status = "🔴 **OFF DUTY**"
    else:
        duty.append(interaction.user.id)
        status = "🟢 **ON DUTY & READY TO MM**"
    save_data(data)
    web_cache_invalidate()
    await interaction.response.send_message(f"⚖️ {interaction.user.mention} is now {status}!")


@bot.tree.command(name="trust", description="Check a trader's Trust Score, Clean Streak & Deck Coins")
async def trust(interaction: discord.Interaction, member: discord.Member = None):
    target = member or interaction.user
    data = load_data()
    stats = get_user_record(data, str(target.id))
    tier_name, tier_color = get_trust_tier(stats["points"])
    age_days = (discord.utils.utcnow() - target.created_at).days
    card = ui.LayoutView(timeout=None)
    card.add_item(
        ui.Container(
            ui.Section(
                ui.TextDisplay(f"## 📊 ━━〔 TRADER TRUST PROFILE 〕━━ 📊\n▸ **Trader:** {target.mention}\n▸ **Tier:** **{tier_name}**"),
                accessory=ui.Thumbnail(target.display_avatar.url),
            ),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(
                f"▸ **Trust Score:** `{stats['points']} pts`\n"
                f"▸ **Verified MM Trades:** `{stats['mm_trades']}`\n"
                f"▸ **Clean Streak:** `🔥 {stats['streak']}`\n"
                f"▸ **Deck Coins:** `🪙 {stats['coins']}`\n"
                f"▸ **Account Age:** `{age_days} days`"
            ),
            accent_colour=tier_color,
        )
    )
    await interaction.response.send_message(view=card)


@bot.tree.command(name="daily", description="Claim your daily Deck Coins reward")
async def daily(interaction: discord.Interaction):
    data = load_data()
    rec = get_user_record(data, str(interaction.user.id))
    now = int(time.time())
    if now - rec["last_daily"] < 86400:
        rem = 86400 - (now - rec["last_daily"])
        hrs, mins = divmod(rem // 60, 60)
        return await interaction.response.send_message(f"⏳ Come back in **{hrs}h {mins}m** to claim your next daily!", ephemeral=True)
    rec["last_daily"] = now
    rec["coins"] += 25
    save_data(data)
    await interaction.response.send_message(f"🪙 Claimed **+25 Deck Coins**! Balance: `{rec['coins']} Coins`", ephemeral=True)


@bot.tree.command(name="shop", description="Open the DealDeck Coins Perks Shop")
async def shop(interaction: discord.Interaction):
    data = load_data()
    rec = get_user_record(data, str(interaction.user.id))
    await interaction.response.send_message(view=ShopView(rec["coins"]), ephemeral=True)


@bot.tree.command(name="watch", description="Get a DM alert whenever a new Order matches your keyword")
async def watch(interaction: discord.Interaction, keyword: str):
    data = load_data()
    kws = data.setdefault("watches", {}).setdefault(str(interaction.user.id), [])
    kw = keyword.strip()[:30]
    if not kw:
        return await interaction.response.send_message("❌ Please enter a keyword.", ephemeral=True)
    if kw in kws:
        kws.remove(kw)
        save_data(data)
        return await interaction.response.send_message(f"🔕 Removed watch keyword: `{kw}`", ephemeral=True)
    if len(kws) >= 3:
        return await interaction.response.send_message("⚠️ Max 3 keywords! Run `/watch` on an existing keyword to remove it first.", ephemeral=True)
    kws.append(kw)
    save_data(data)
    await interaction.response.send_message(f"🔔 Watching **`{kw}`**! I'll DM you when a matching Order is posted.", ephemeral=True)


@bot.tree.command(name="flag_scammer", description="[Admin] Flag a User ID in the Scammer Scanner & Website Verifier")
async def flag_scammer(interaction: discord.Interaction, user_id: str, reason: str):
    if not is_staff_or_mm(interaction.user, interaction.guild):
        return await interaction.response.send_message("❌ Staff only.", ephemeral=True)
    clean_id = re.sub(r"\D", "", user_id)
    if len(clean_id) < 17:
        return await interaction.response.send_message("❌ Invalid User ID.", ephemeral=True)
    data = load_data()
    data["scammers"][clean_id] = reason[:200]
    save_data(data)
    web_cache_invalidate()
    await interaction.response.send_message(f"🚨 Flagged `{clean_id}` in Scammer Scanner & Website Verifier (`{reason[:200]}`).", ephemeral=True)


@bot.tree.command(name="automod", description="[Owner/Admin] Toggle AutoMod ON or OFF")
async def automod_cmd(interaction: discord.Interaction, enabled: bool):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    data = load_data()
    data["settings"]["automod"] = enabled
    save_data(data)
    await interaction.edit_original_response(
        content=f"🤖 AutoMod is now **{'ON ✅' if enabled else 'OFF ❌'}**."
    )


@bot.tree.command(name="automod_role_whitelist", description="[Owner] Toggle a role that AutoMod skips")
async def automod_role_whitelist(interaction: discord.Interaction, role: discord.Role):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    data = load_data()
    roles = data.setdefault("settings", {}).setdefault("automod_whitelist_roles", [])
    if role.id in roles:
        roles.remove(role.id)
        message = f"🛡️ AutoMod is active again for members with {role.mention}."
    else:
        roles.append(role.id)
        message = f"✅ AutoMod will skip members with {role.mention}."
    save_data(data)
    await interaction.response.send_message(message, ephemeral=True)


@bot.tree.command(name="automod_test", description="[Staff] Privately preview AutoMod rules without taking action")
async def automod_test(interaction: discord.Interaction, text: str):
    if not is_staff_or_mm(interaction.user, interaction.guild):
        return await interaction.response.send_message("❌ Staff only.", ephemeral=True)
    if len(text) > 1000:
        return await interaction.response.send_message("❌ Test text must be 1,000 characters or fewer.", ephemeral=True)
    await interaction.response.defer(ephemeral=True, thinking=True)
    matches = []
    if contains_link(text):
        matches.append("LINK (message removed)")
    if find_bad_word(text):
        matches.append("PROFANITY (message removed and strike recorded)")
    if matches_any(SCAM_PHRASE_PATTERNS, text):
        matches.append("SCAM (message removed)")
    if matches_any(FAKE_MM_PATTERNS, text):
        matches.append("FAKE_MM (message removed)")
    if matches_any(REMINDER_PATTERNS, text):
        matches.append("SAFETY REMINDER")
    if AUTOMOD_AI_ENABLED:
        verdict = await groq_automod_check(text)
        if verdict["action"] != "ALLOW":
            matches.append(f"Groq AutoMod: {verdict['category']} — {verdict['reason']}")
        elif any(
            error_word in verdict["reason"].casefold()
            for error_word in ("error", "timeout", "unavailable", "failed", "rate limit")
        ):
            matches.append(f"Groq AutoMod check failed: {verdict['reason']}")
        else:
            matches.append(f"Groq AutoMod: allowed — {verdict['reason']}")
    result = "\n".join(f"• {match}" for match in matches) if matches else "No configured text rule matched."
    await interaction.followup.send(
        f"🧪 **Dry run only — no action was taken.**\n{result}",
        ephemeral=True,
    )


@bot.tree.command(name="happy_hour", description="[Owner/Admin] Toggle 2x Trust Points & Coins Happy Hour")
async def happy_hour(interaction: discord.Interaction, active: bool):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    data = load_data()
    data["settings"]["happy_hour"] = active
    save_data(data)
    await interaction.response.send_message(f"⚡ **2X HAPPY HOUR** is now **{'LIVE 🎉' if active else 'ENDED'}**!")


@bot.tree.command(name="setup_counters", description="[Owner] Create 3 auto-updating Member/MM/Trade counters at top of server")
async def setup_counters(interaction: discord.Interaction):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner only.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    ow = {guild.default_role: discord.PermissionOverwrite(connect=False, view_channel=True)}
    c1 = await guild.create_voice_channel(f"👥・Members: {guild.member_count}", overwrites=ow, position=0)
    c2 = await guild.create_voice_channel("⚖️・Staff Online: 0", overwrites=ow, position=1)
    c3 = await guild.create_voice_channel("✅・Safe Trades: 0", overwrites=ow, position=2)
    data = load_data()
    data["counters"] = {"members": c1.id, "mms": c2.id, "trades": c3.id}
    save_data(data)
    await interaction.followup.send("✅ Sidebar Counters created! They auto-update every 10 minutes.", ephemeral=True)


@bot.tree.command(name="auction", description="[Staff] Start a Live Dutch Auction")
async def auction(interaction: discord.Interaction, item: str, start_price: int, min_price: int, drop_amount: int, interval_seconds: int = 30, currency: str = "Credits"):
    if not is_staff_or_mm(interaction.user, interaction.guild):
        return await interaction.response.send_message("❌ Staff/MMs only.", ephemeral=True)
    if start_price <= min_price or drop_amount <= 0 or interval_seconds < 10 or min_price < 0:
        return await interaction.response.send_message("❌ Invalid auction numbers.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    target = find_channel_by_keyword(interaction.guild, "auction") or interaction.channel
    ping_role = discord.utils.get(interaction.guild.roles, name="🔨 Auction Pings")
    auc_view = DutchAuctionView(item, start_price, min_price, drop_amount, currency, interaction.guild.icon.url if interaction.guild.icon else None)
    if ping_role:
        await target.send(content=f"{ping_role.mention} — New Dutch Auction starting now!")
    msg = await target.send(view=auc_view)
    bot.live_auction_info = {"item": item, "price": f"{start_price:,} {currency}"}
    web_cache_invalidate()
    await interaction.followup.send(f"🔨 Live Auction started in {target.mention}!", ephemeral=True)
    while not auc_view.claimed and auc_view.current_price > min_price:
        await asyncio.sleep(interval_seconds)
        if auc_view.claimed:
            break
        auc_view.current_price = max(min_price, auc_view.current_price - drop_amount)
        bot.live_auction_info = {"item": item, "price": f"{auc_view.current_price:,} {currency}"}
        auc_view._build()
        try:
            await msg.edit(view=auc_view)
        except Exception:
            break
    bot.live_auction_info = None
    web_cache_invalidate()


@bot.tree.command(name="post_value", description="[Analyst/Staff] Post a Market Value Alert")
@app_commands.choices(trend=[
    app_commands.Choice(name="📈 Rising Fast", value="📈 Rising Fast"),
    app_commands.Choice(name="📉 Dropping / Crash", value="📉 Dropping / Crash"),
    app_commands.Choice(name="⚖️ Stable Value", value="⚖️ Stable Value"),
])
async def post_value(interaction: discord.Interaction, category: str, item: str, trend: app_commands.Choice[str], rate: str, note: str = "Market update"):
    if not is_analyst_or_staff(interaction.user, interaction.guild):
        return await interaction.response.send_message("❌ Analysts/Staff only.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    target = find_channel_by_keyword(interaction.guild, "value-board") or interaction.channel
    _d = load_data()
    _d.setdefault("values", []).append({
        "category": category[:60], "item": item[:80], "trend": trend.value, "rate": rate[:60],
        "note": note[:200], "by": interaction.user.display_name, "ts": int(time.time()),
    })
    _d["values"] = _d["values"][-100:]
    save_data(_d)
    ping_role = discord.utils.get(interaction.guild.roles, name="💹 Value Alerts")
    color = 0x06D6A0 if "Rising" in trend.value else (0xEF476F if "Dropping" in trend.value else 0x4CC9F0)
    card = ui.LayoutView(timeout=None)
    card.add_item(
        ui.Container(
            ui.Section(
                ui.TextDisplay("## 💹 ━━〔 MARKET VALUE ALERT 〕━━ 💹\n-# Official Market Analyst report"),
                accessory=ui.Thumbnail(interaction.user.display_avatar.url),
            ),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(f"▸ **Category:** `{category}`\n▸ **Item:** **{item}**\n▸ **Trend:** {trend.value}\n▸ **Rate:** `{rate}`\n▸ **Note:** {note}"),
            accent_colour=color,
        )
    )
    if ping_role:
        await target.send(content=ping_role.mention)
    await target.send(view=card)
    await interaction.followup.send(f"✅ Value alert posted in {target.mention}!", ephemeral=True)


@bot.tree.command(name="appeal", description="Appeal an AutoMod strike or timeout to staff")
async def appeal(interaction: discord.Interaction, reason: str):
    data = load_data()
    uid = str(interaction.user.id)
    strikes = active_strikes(data, uid)
    if not strikes:
        return await interaction.response.send_message("✅ You have no active AutoMod strikes to appeal.", ephemeral=True)
    now = time.time()
    if now - data.get("appeals", {}).get(uid, 0) < 86400:
        return await interaction.response.send_message("⏳ You already sent an appeal in the last 24 hours. Please wait for staff to review it.", ephemeral=True)
    log_ch = get_mod_log_channel(interaction.guild)
    if not log_ch:
        return await interaction.response.send_message("❌ No staff log channel was found. Please message a staff member directly.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)

    last = strikes[-1]
    total = sum(s.get("w", 1) for s in strikes)
    summary = (
        f"### 📨 ━━〔 AUTOMOD APPEAL 〕━━ 📨\n"
        f"▸ **User:** {interaction.user.mention} (`{interaction.user.id}`)\n"
        f"▸ **Active Strikes:** `{total}`\n"
        f"▸ **Last Violation:** `{last.get('cat')}` — {discord.utils.escape_mentions(str(last.get('reason', '')))}\n"
        f"▸ **Appeal:** {discord.utils.escape_mentions(reason[:500])}"
    )
    try:
        msg = await log_ch.send(view=AppealView(summary=summary))
    except Exception:
        return await interaction.followup.send("❌ I couldn't reach the staff channel. Please message a staff member directly.", ephemeral=True)

    data = load_data()
    data.setdefault("appeals", {})[uid] = now
    logs = data.setdefault("mod_logs", {})
    logs[str(msg.id)] = {"type": "appeal", "user_id": interaction.user.id, "strike_id": None, "summary": summary, "reason": reason[:200], "accent": 0x4CC9F0}
    while len(logs) > 500:
        logs.pop(next(iter(logs)))
    save_data(data)
    await interaction.followup.send("📨 Your appeal was sent to staff. You'll get a DM with their decision.", ephemeral=True)


@bot.tree.command(name="strikes", description="[Staff] View a member's active AutoMod strikes")
async def strikes_cmd(interaction: discord.Interaction, member: discord.Member):
    if not is_staff_or_mm(interaction.user, interaction.guild):
        return await interaction.response.send_message("❌ Staff only.", ephemeral=True)
    data = load_data()
    lst = active_strikes(data, str(member.id))
    if not lst:
        return await interaction.response.send_message(f"✅ {member.display_name} has no active strikes.", ephemeral=True)
    lines = [
        f"`{i}.` <t:{int(s['ts'])}:R> — `{s.get('cat')}` (+{s.get('w', 1)}) {discord.utils.escape_mentions(str(s.get('reason', '')))}"
        for i, s in enumerate(lst, 1)
    ]
    total = sum(s.get("w", 1) for s in lst)
    await interaction.response.send_message(
        f"📋 **{member.display_name}** — `{total}` active strike points (expire after {STRIKE_EXPIRY_DAYS} days)\n" + "\n".join(lines),
        ephemeral=True,
    )


@bot.tree.command(name="automod_whitelist", description="[Owner] Toggle a channel where AutoMod is skipped")
async def automod_whitelist(interaction: discord.Interaction, channel: discord.TextChannel):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    data = load_data()
    wl = data["settings"].setdefault("automod_whitelist", [])
    if channel.id in wl:
        wl.remove(channel.id)
        msg = f"🛡️ AutoMod is **active again** in {channel.mention}."
    else:
        wl.append(channel.id)
        msg = f"✅ AutoMod will now **skip** {channel.mention}."
    save_data(data)
    await interaction.response.send_message(msg, ephemeral=True)


@bot.tree.command(name="server_report_panel", description="[Owner] Post the server and user report panel")
async def server_report_panel(interaction: discord.Interaction, channel: discord.TextChannel):
    if not is_owner_or_allowed(interaction):
        return await interaction.response.send_message("❌ Owner/Authorized ID only.", ephemeral=True)
    embed = discord.Embed(
        title="Report a Server or User",
        description=(
            "Use these buttons to privately report a suspicious Discord server or user to DealDeck staff. "
            "Server reports are checked against the owner-reviewed registry."
        ),
        color=0xEF476F,
    )
    try:
        message = await channel.send(embed=embed, view=ServerReportsPanelView())
    except discord.HTTPException as exc:
        print(f"[Server Report Panel] Could not post panel: {exc!r}")
        return await interaction.response.send_message("❌ I couldn't post the report panel. Check my channel permissions.", ephemeral=True)
    await interaction.response.send_message(f"✅ Report panel posted in {message.channel.mention}.", ephemeral=True)


@bot.tree.command(name="check_server", description="Check a Discord invite against the owner-reviewed safety registry")
async def check_server(interaction: discord.Interaction, invite: str):
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        metadata = await fetch_server_invite_metadata(invite)
    except ValueError as exc:
        return await interaction.followup.send(f"❌ {exc}", ephemeral=True)
    except discord.HTTPException as exc:
        print(f"[Server Check] Invite lookup failed: {exc!r}")
        return await interaction.followup.send("❌ I couldn't look up that invite. Check that it is valid and try again.", ephemeral=True)

    data = load_data()
    server_id = str(metadata["id"])
    registry = data.get("server_registry", {})
    record = registry.get(server_id)
    server_reports = [
        report for report in data.get("server_reports", {}).values()
        if report.get("type") == "server"
        and str(report.get("server_id")) == server_id
    ]
    pending_count = sum(report.get("status") == "pending" for report in server_reports)
    if record is None and pending_count:
        record = {"status": "pending"}
    status = (record or {}).get("status", "unreported")
    reporter_statuses = {"scam", "pending"} if status == "scam" else {"pending"}
    reporter_ids = [
        report.get("reporter_id") for report in server_reports
        if report.get("status") in reporter_statuses and report.get("reporter_id")
    ]
    embed = build_server_status_embed(metadata, record, pending_count, reporter_ids)
    check_view = ServerCheckView(status, metadata["invite_code"])
    if check_view.children:
        await interaction.followup.send(
            embed=embed,
            view=check_view,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
    else:
        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


# ===================== START WITH BACKOFF =====================
async def _reset_failed_bot_http_session():
    await bot.http.close()
    bot.http.connector = aiohttp.TCPConnector(limit=0)


async def _run_with_backoff():
    if WEB_ENABLED:
        await bot.start_web_server()
    backoff = 30
    while True:
        try:
            await bot.start(BOT_TOKEN)
            break
        except discord.LoginFailure:
            print("❌ Invalid BOT_TOKEN — reset it in the Discord Developer Portal.")
            break
        except discord.PrivilegedIntentsRequired:
            print("❌ Enable SERVER MEMBERS, PRESENCE and MESSAGE CONTENT intents in the Developer Portal.")
            break
        except discord.HTTPException as e:
            await _reset_failed_bot_http_session()
            if e.status == 429:
                print(f"⚠️ Discord 429 rate limit on startup. Waiting {backoff}s before retrying...", flush=True)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 300)
            else:
                print(f"❌ Discord HTTPException ({e.status}): {e}. Retrying in {backoff}s...", flush=True)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 300)
        except Exception as e:
            await _reset_failed_bot_http_session()
            print(f"❌ Unexpected startup error: {e!r}. Retrying in {backoff}s...", flush=True)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 300)


async def _main():
    try:
        await _run_with_backoff()
    finally:
        await bot.close()


if __name__ == "__main__":
    if not BOT_TOKEN or "PASTE_YOUR" in BOT_TOKEN:
        print("❌ Please set BOT_TOKEN first.")
    else:
        try:
            asyncio.run(_main())
        except KeyboardInterrupt:
            print("Bot stopped.")