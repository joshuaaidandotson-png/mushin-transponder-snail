"""Transponder Snail — Mushin Guild bot (RELL Seas).

Runs the Mushin [RS] server: rules access panel, role menus, information desk,
welcome messages, auto-moderation, and /ally, /kos, /order.
Token comes from the DISCORD_TOKEN environment variable.
"""
import os
import re
import json
import time
import datetime as dt
from collections import defaultdict, deque
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

from content import RULES, INFO, ROLE_MENUS, BLUE, GREEN, VIOLET, RED, ROMAN, numerals, split_label

GUILD_ID = 1567848255138566154
CH = {
    "welcome": 1571648237532741715,
    "rules": 1571648256130416801,
    "apply": 1571648274983682068,
    "roles": 1571648295174938784,
    "info": 1579619053079756941,
    "allies": 1571648387730636851,
    "enemies": 1571648407087612005,
    "orders": 1579775316732149770,
}
MODLOG_NAME = "録・mod-logs"
TZ = ZoneInfo("America/Chicago")
HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "state.json")

STAFF_ROLES = {"President", "Vice-President", "Quorum", "Executive", "[+] Guild Administrator"}
LEADER_ROLES = ["President", "Vice-President", "Quorum"]

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix="§", intents=intents, help_command=None)


# ───────────────────────── helpers ─────────────────────────
def stamp():
    return dt.datetime.now(TZ).strftime("%m/%d/%y — %H:%M")


def embed(title, desc, color=VIOLET, footer="Mushin Guild"):
    e = discord.Embed(title=title, description=desc, color=color)
    e.set_footer(text=f"Mushin Guild • {footer} • {stamp()}")
    return e


def role(guild, name):
    return discord.utils.find(lambda r: r.name == name, guild.roles)


def emoji(guild, name):
    return discord.utils.get(guild.emojis, name=name)


def rn(guild, text):
    def look(name):
        e = discord.utils.get(guild.emojis, name=name)
        return str(e) if e else None
    return numerals(text, look)


def chan(guild, key):
    return guild.get_channel(CH[key])


def modlog(guild):
    return discord.utils.get(guild.text_channels, name=MODLOG_NAME)


def is_staff(member):
    if not isinstance(member, discord.Member):
        return False
    if member.guild_permissions.administrator or member.guild_permissions.moderate_members:
        return True
    return any(r.name in STAFF_ROLES for r in member.roles)


def rank_at_least(min_role):
    async def predicate(inter: discord.Interaction):
        r = role(inter.guild, min_role)
        if inter.user.guild_permissions.administrator or (r and inter.user.top_role >= r):
            return True
        await inter.response.send_message(f"You need {min_role} or higher for this.", ephemeral=True)
        return False
    return app_commands.check(predicate)


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {"warns": {}}


def save_state(s):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(s, f)
    except Exception:
        pass


STATE = load_state()


# ───────────────────────── rules panel ─────────────────────────
class RulesSelect(discord.ui.Select):
    def __init__(self):
        super().__init__(placeholder="📜 Read a rules section…", custom_id="mushin:rules",
                         options=[discord.SelectOption(label=v[0], value=k) for k, v in RULES.items()])

    async def callback(self, inter):
        label, emo, text = RULES[self.values[0]]
        num, name = split_label(label)
        head = rn(inter.guild, f"{num}. ") if num else ""
        e = embed(f"Mushin Guild • {name}", f"### {head}{name}\n" + text, VIOLET, "Rules & Guidelines")
        em = emoji(inter.guild, emo)
        if em:
            e.set_thumbnail(url=em.url)
        await inter.response.send_message(embed=e, ephemeral=True)


class AcceptButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="I Acknowledge", style=discord.ButtonStyle.success, emoji="📜",
                         custom_id="mushin:accept")

    async def callback(self, inter):
        r = role(inter.guild, "Mushin Guild")
        if r is None:
            return await inter.response.send_message("The Mushin Guild role is missing. Tell staff.", ephemeral=True)
        if r in inter.user.roles:
            return await inter.response.send_message("You already have access. Welcome back!", ephemeral=True)
        await inter.user.add_roles(r, reason="Accepted the rules")
        roles_ch, info_ch = chan(inter.guild, "roles"), chan(inter.guild, "info")
        e = embed("Access Granted",
                  f"Welcome aboard, {inter.user.mention}! The server is unlocked.\n\n"
                  f"Ⅰ. Pick your roles in {roles_ch.mention}.\n"
                  f"Ⅱ. Check {info_ch.mention} for anything you need.", GREEN, "Rules & Guidelines")
        e.description = rn(inter.guild, e.description)
        await inter.response.send_message(embed=e, ephemeral=True)
        await log(inter.guild, "Rules acknowledged", f"{inter.user.mention} received {r.mention}.", GREEN)
        await dm(inter.user, "Access Granted", "You acknowledged the Mushin rules and received **Mushin Guild**. "
                 "The rest of the server is unlocked. Join the guild in 申・apply!")


async def dm(user, title, text):
    try:
        await user.send(embed=embed(title, text, VIOLET, "Transponder Snail"))
    except discord.HTTPException:
        pass


class JoinButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="Join Mushin Guild", style=discord.ButtonStyle.primary, emoji="🐉",
                         custom_id="mushin:join")

    async def callback(self, inter):
        g, m = inter.guild, inter.user
        gate, start = role(g, "Mushin Guild"), role(g, "Associate")
        if gate and gate not in m.roles:
            return await inter.response.send_message(
                f"Acknowledge the rules in {chan(g, 'rules').mention} first.", ephemeral=True)
        ranks = [role(g, n) for n in ["Associate", "Agent", "Enforcer", "Trustee", "Executive", "Quorum",
                                      "Vice-President", "President"]]
        if any(r in m.roles for r in ranks if r):
            return await inter.response.send_message("You're already a member of Mushin!", ephemeral=True)
        await m.add_roles(start, reason="Joined Mushin Guild")
        tr = role(g, "Traveler")
        if tr and tr in m.roles:
            await m.remove_roles(tr, reason="Joined Mushin Guild")
        await inter.response.send_message(embed=embed(
            "Welcome to Mushin!", f"You're now an {start.mention}. The Guild channels are unlocked. "
            "Attend trainings and events and answer orders to rank up!", GREEN, "Joining Mushin"), ephemeral=True)
        await log(g, "New guild member", f"{m.mention} joined Mushin as {start.mention}.", GREEN)
        await dm(m, "Welcome to Mushin!", "You joined the Mushin Guild as **Associate**. Have fun and rank up quickly!")


class JoinView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(JoinButton())


class RulesView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(RulesSelect())
        self.add_item(AcceptButton())


# ───────────────────────── role menus ─────────────────────────
class RoleMenu(discord.ui.Select):
    def __init__(self, key):
        ph, emo, names, mx = ROLE_MENUS[key]
        super().__init__(placeholder=ph, min_values=0, max_values=mx, custom_id=f"mushin:roles:{key}",
                         options=[discord.SelectOption(label=n, value=n) for n in names])
        self.names = names

    async def callback(self, inter):
        g, m = inter.guild, inter.user
        want = {role(g, n) for n in self.values} - {None}
        group = {role(g, n) for n in self.names} - {None}
        remove = [r for r in group - want if r in m.roles]
        add = [r for r in want if r not in m.roles]
        if remove:
            await m.remove_roles(*remove, reason="Role menu")
        if add:
            await m.add_roles(*add, reason="Role menu")
        picked = ", ".join(self.values) if self.values else "none"
        await inter.response.send_message(f"✅ Updated: {picked}", ephemeral=True)
        if add or remove:
            lines = [f"➕ **{r.name}**" for r in add] + [f"➖ {r.name}" for r in remove]
            await dm(m, "Roles Updated", "\n".join(lines) + "\n\nChange them anytime in 選・roles.")


class RolesView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        for k in ["faction", "style", "weapon", "jobs", "type"]:
            self.add_item(RoleMenu(k))


class PingsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        for k in ["platform", "region", "pings"]:
            self.add_item(RoleMenu(k))


# ───────────────────────── information desk ─────────────────────────
class InfoSelect(discord.ui.Select):
    def __init__(self):
        super().__init__(placeholder="📖 Open a section…", custom_id="mushin:info",
                         options=[discord.SelectOption(label=v[0], value=k) for k, v in INFO.items()])

    async def callback(self, inter):
        label, emo, color, title, text = INFO[self.values[0]]
        g = inter.guild
        leaders = []
        for rn in LEADER_ROLES:
            r = role(g, rn)
            if r and r.members:
                leaders.append(f"**{rn}**: " + ", ".join(m.mention for m in r.members))
        mentor = role(g, "Mentor")
        text = text.replace("{leaders}", "\n".join(leaders) or "To be announced.")
        text = text.replace("{mentor}", mentor.mention if mentor else "Mentor")
        e = embed(title, rn(g, text), color, "Information Desk")
        em = emoji(g, emo)
        if em:
            e.set_thumbnail(url=em.url)
        await inter.response.send_message(embed=e, ephemeral=True)


class InfoView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(InfoSelect())


# ───────────────────────── orders ─────────────────────────
class OrderView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Acknowledge", style=discord.ButtonStyle.primary, emoji="🫡",
                       custom_id="mushin:order_ack")
    async def ack(self, inter, button):
        e = inter.message.embeds[0]
        field = next((f for f in e.fields if f.name.startswith("Acknowledged")), None)
        current = [] if (field is None or field.value == "—") else field.value.split(", ")
        if inter.user.mention in current:
            return await inter.response.send_message("You already acknowledged this order.", ephemeral=True)
        current.append(inter.user.mention)
        e.clear_fields()
        e.add_field(name=f"Acknowledged ({len(current)})", value=", ".join(current)[:1024], inline=False)
        await inter.response.edit_message(embed=e)


# ───────────────────────── auto-moderation ─────────────────────────
INVITE_RE = re.compile(r"(discord\.gg|discord(app)?\.com/invite|dsc\.gg)/\S+", re.I)
SCAM_RE = re.compile(
    r"(free\s*nitro|nitro\s*(gift|giveaway)|steam\s*gift|claim\s*your\s*(robux|nitro)|free\s*robux|"
    r"d[i1l]sc[o0]rd-?(gift|nitro|app)\.(?!com\b)\w+|disc[o0]rd\.(gift|ru|cc|xyz|biz)|"
    r"st[e3]amcommun[i1]ty\.(?!com\b)\w+|steamcomunity|roblox\.com\.\w+|r[o0]bl[o0]x-?(gift|promo)\.\w+|"
    r"grabify|iplogger|2no\.co|bit\.ly/\S*robux)", re.I)
SLUR_RE = re.compile(r"\b(n[i1!]gg(a|er|uh)s?|f[a@]gg?(ot)?s?|r[e3]t[a@]rds?|tr[a@]nn(y|ies)|k[i1]ke|ch[i1]nk|sp[i1]c)\b", re.I)

FLOOD_N, FLOOD_SECS = 6, 7          # messages in seconds
DUP_N, DUP_SECS = 4, 45             # same text repeated
MENTION_LIMIT = 5                   # unique users/roles in one message
CAPS_MIN_LEN, CAPS_RATIO = 16, 0.75
EMOJI_LIMIT = 12
JOIN_RAID_N, JOIN_RAID_SECS = 8, 60

recent = defaultdict(lambda: deque(maxlen=20))   # user_id -> (time, content)
joins = deque(maxlen=50)


async def log(guild, title, desc, color=RED):
    c = modlog(guild)
    if c:
        try:
            await c.send(embed=embed(title, desc, color, "Mod Log"))
        except discord.HTTPException:
            pass


async def strike(msg, reason, minutes=None, delete=True):
    m, g = msg.author, msg.guild
    if delete:
        try:
            await msg.delete()
        except discord.HTTPException:
            pass
    warns = STATE["warns"].get(str(m.id), [])
    now = time.time()
    warns = [w for w in warns if now - w < 86400] + [now]
    STATE["warns"][str(m.id)] = warns
    save_state(STATE)
    if minutes is None:
        minutes = {1: 0, 2: 5, 3: 60}.get(len(warns), 1440)
    action = "Message removed"
    if minutes:
        try:
            await m.timeout(dt.timedelta(minutes=minutes), reason=f"AutoMod: {reason}")
            action = f"Timed out for {minutes} min"
        except discord.HTTPException:
            action = "Timeout failed (check role order)"
    try:
        await msg.channel.send(f"{m.mention} ⚠️ {reason}. {action.split(' (')[0]}.", delete_after=8)
    except discord.HTTPException:
        pass
    await log(g, f"AutoMod • {reason}",
              f"**Member**: {m.mention} ({m})\n**Channel**: {msg.channel.mention}\n**Action**: {action}\n"
              f"**Strikes (24h)**: {len(warns)}\n**Content**: {discord.utils.escape_markdown(msg.content[:900]) or '—'}")


@bot.event
async def on_message(msg: discord.Message):
    if msg.author.bot or not msg.guild or msg.guild.id != GUILD_ID:
        return
    if is_staff(msg.author):
        return
    text = msg.content or ""
    now = time.time()

    if SCAM_RE.search(text):
        return await strike(msg, "Scam or phishing link", minutes=1440)
    if SLUR_RE.search(text):
        return await strike(msg, "Slurs and hate speech aren't allowed")
    if INVITE_RE.search(text):
        return await strike(msg, "Server invites aren't allowed (Rule Ⅴ)")
    uniq = {u.id for u in msg.mentions if not u.bot} | {r.id for r in msg.role_mentions}
    if msg.mention_everyone or len(uniq) >= MENTION_LIMIT:
        return await strike(msg, "Mass mentions aren't allowed (Rule Ⅴ)", minutes=10)

    q = recent[msg.author.id]
    q.append((now, text.strip().lower()))
    burst = [t for t, _ in q if now - t <= FLOOD_SECS]
    if len(burst) >= FLOOD_N:
        q.clear()
        try:
            await msg.channel.purge(limit=25, check=lambda x: x.author.id == msg.author.id, after=dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=FLOOD_SECS + 3))
        except discord.HTTPException:
            pass
        return await strike(msg, "Slow down, that's spam (Rule Ⅴ)", minutes=5, delete=False)
    if text and sum(1 for t, c in q if c == text.strip().lower() and now - t <= DUP_SECS) >= DUP_N:
        q.clear()
        return await strike(msg, "Repeated messages count as spam (Rule Ⅴ)")

    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) >= CAPS_MIN_LEN and sum(ch.isupper() for ch in letters) / len(letters) >= CAPS_RATIO:
        return await strike(msg, "Caps walls aren't allowed (Rule Ⅴ)", minutes=0)
    emo_count = len(re.findall(r"<a?:\w+:\d+>", text)) + sum(1 for ch in text if ord(ch) >= 0x1F300)
    if emo_count >= EMOJI_LIMIT:
        return await strike(msg, "Emoji walls aren't allowed (Rule Ⅴ)", minutes=0)


@bot.event
async def on_message_edit(before, after):
    if after.content != before.content:
        await on_message(after)


# ───────────────────────── welcome & raid watch ─────────────────────────
@bot.event
async def on_member_join(m: discord.Member):
    if m.guild.id != GUILD_ID:
        return
    now = time.time()
    joins.append(now)
    recent_joins = [t for t in joins if now - t <= JOIN_RAID_SECS]
    age_days = (dt.datetime.now(dt.timezone.utc) - m.created_at).days
    if len(recent_joins) >= JOIN_RAID_N:
        q = role(m.guild, "Quorum")
        await log(m.guild, "⚠️ Possible raid",
                  f"{len(recent_joins)} joins in the last {JOIN_RAID_SECS}s. {q.mention if q else ''}")
    if age_days < 3:
        await log(m.guild, "New account joined", f"{m.mention} ({m}) — account is {age_days} day(s) old.", 0xF5A524)

    c = chan(m.guild, "welcome")
    rules, roles_ch, info = chan(m.guild, "rules"), chan(m.guild, "roles"), chan(m.guild, "info")
    desc = (f"Welcome to Mushin, {m.mention}! This guild is a place for everyone to be whatever they want "
            f"to be, and for dreams to be achieved within the seas of RELL.\n\n"
            f"**Guild Access**\n"
            f"Ⅰ. Go to {rules.mention} to read our guidelines and rules.\n"
            f"Ⅱ. Once you understand them, press **I Acknowledge** to receive guild access.\n"
            f"Ⅲ. Customize your roles in {roles_ch.mention} and check {info.mention} for anything you need.\n\n"
            f"Thanks for joining our journey!")
    e = discord.Embed(title="無心 • Welcome to Mushin", description=rn(m.guild, desc), color=VIOLET)
    e.set_thumbnail(url=m.display_avatar.url)
    e.set_image(url="attachment://banner_welcome.png")
    e.set_footer(text=f"Mushin Guild • {stamp()}")
    f = discord.File(os.path.join(HERE, "banner_welcome.png"), filename="banner_welcome.png")
    await c.send(content=m.mention, embed=e, file=f, allowed_mentions=discord.AllowedMentions(users=True))


@bot.event
async def on_member_remove(m: discord.Member):
    if m.guild.id == GUILD_ID:
        await log(m.guild, "Member left", f"{m} ({m.id})", 0x8A8F98)


# ───────────────────────── commands ─────────────────────────
async def panel_list(channel, field, line=None, remove=None):
    """Add or remove a line in the list field of the bot's panel embed in this channel."""
    async for msg in channel.history(limit=50, oldest_first=True):
        if msg.author.id == bot.user.id and msg.embeds and any(f.name == field for f in msg.embeds[0].fields):
            e = msg.embeds[0]
            f = next(f for f in e.fields if f.name == field)
            items = [] if f.value.strip() in ("・ N/A", "N/A", "—") else f.value.split("\n")
            if line:
                items.append(line)
            if remove:
                items = [i for i in items if remove.lower() not in i.lower()]
            idx = [x.name for x in e.fields].index(field)
            e.set_field_at(idx, name=field, value=("\n".join(items) or "・ N/A")[:1024], inline=False)
            e.set_footer(text=f"Mushin Guild • Updated {stamp()}")
            await msg.edit(embed=e)
            return True
    return False


@bot.tree.command(name="ally", description="Add an allied group and its representative")
@app_commands.describe(group="Group, guild or crew name", representative="Their representative in this server")
@rank_at_least("Quorum")
async def ally(inter: discord.Interaction, group: str, representative: discord.Member = None):
    c = chan(inter.guild, "allies")
    r = role(inter.guild, "Allied Representative")
    if representative and r:
        await representative.add_roles(r, reason=f"Ally representative for {group}")
    line = f"・ **{group}**" + (f" — {representative.mention}" if representative else "")
    ok = await panel_list(c, "Allies & Friendships", line=line)
    await inter.response.send_message(f"{group} added to {c.mention}." if ok else "Couldn't find the allies panel.",
                                      ephemeral=True)
    await log(inter.guild, "Alliance added", f"{group} by {inter.user.mention}", GREEN)


@bot.tree.command(name="unally", description="Remove a group from the allies list")
@rank_at_least("Quorum")
async def unally(inter: discord.Interaction, group: str):
    c = chan(inter.guild, "allies")
    await panel_list(c, "Allies & Friendships", remove=group)
    await inter.response.send_message(f"{group} removed from {c.mention}.", ephemeral=True)


@bot.tree.command(name="kos", description="Add a Kill-on-Sight target")
@app_commands.describe(target="Roblox username, crew or organization", reason="Why they're KoS",
                       reward="Optional reward for kills")
@rank_at_least("Executive")
async def kos(inter: discord.Interaction, target: str, reason: str, reward: str = ""):
    c = chan(inter.guild, "enemies")
    line = f"・ **{target}** — {reason}" + (f" ・ 💰 {reward}" if reward else "")
    ok = await panel_list(c, "Enemies", line=line)
    await inter.response.send_message(f"{target} added to {c.mention}." if ok else "Couldn't find the enemies panel.",
                                      ephemeral=True)
    await log(inter.guild, "KoS added", f"{target} by {inter.user.mention}: {reason}", RED)


@bot.tree.command(name="unkos", description="Remove a target from the KoS list")
@rank_at_least("Executive")
async def unkos(inter: discord.Interaction, target: str):
    c = chan(inter.guild, "enemies")
    await panel_list(c, "Enemies", remove=target)
    await inter.response.send_message(f"{target} removed from {c.mention}.", ephemeral=True)


@bot.tree.command(name="order", description="Issue an order to guild members")
@app_commands.describe(request="What you're requesting from Mushin (what, where, when)")
@rank_at_least("Executive")
async def order(inter: discord.Interaction, request: str):
    c = chan(inter.guild, "orders")
    e = embed("Mushin Guild • Order", f"**Order**\n\n{inter.user.mention} has requested **{request}** from Mushin!",
              RED, "Orders")
    em = emoji(inter.guild, "info_orders")
    if em:
        e.set_thumbnail(url=em.url)
    e.add_field(name="Acknowledged (0)", value="—", inline=False)
    await c.send(content="@here", embed=e, view=OrderView(),
                 allowed_mentions=discord.AllowedMentions(everyone=True))
    await inter.response.send_message(f"Order posted in {c.mention}.", ephemeral=True)


@bot.tree.command(name="unwarn", description="Clear a member's AutoMod strikes")
@rank_at_least("Executive")
async def unwarn(inter: discord.Interaction, member: discord.Member):
    STATE["warns"].pop(str(member.id), None)
    save_state(STATE)
    await inter.response.send_message(f"Cleared AutoMod strikes for {member.mention}.", ephemeral=True)


# ───────────────────────── startup ─────────────────────────
@bot.event
async def setup_hook():
    for v in (RulesView(), RolesView(), PingsView(), InfoView(), OrderView(), JoinView()):
        bot.add_view(v)
    g = discord.Object(id=GUILD_ID)
    bot.tree.copy_global_to(guild=g)
    await bot.tree.sync(guild=g)
    bot.tree.clear_commands(guild=None)
    await bot.tree.sync()


@bot.event
async def on_ready():
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name="the seas of RELL"))
    print(f"READY as {bot.user} ({bot.user.id})", flush=True)


if __name__ == "__main__":
    bot.run(os.environ["DISCORD_TOKEN"])
