"""Transponder Snail — Mushin Guild bot (RELL Seas).

Rules panel buttons, the I Acknowledge and Join Mushin reaction roles, role pickers, the information desk,
welcome messages, ally/enemy panels, RELL update pings, auto-moderation, and /ally, /kos, /order, /unwarn.
Panels are posted once over the REST API; every button here is a persistent dynamic item, so they keep
working across restarts. Token comes from the DISCORD_TOKEN environment variable.
"""
import os
import re
import json
import time
import asyncio
import datetime as dt
from collections import defaultdict, deque

import discord
from discord import app_commands
from discord.ext import commands

import content as C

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
    "rell_updates": 1571648350120443904,
    "logs": 1571649049138954260,  # 審・void-century
}
KEY_ROLE = "Mushin Key"
RELL_PING_ROLE = "[🔔] Rell Updates"
ALLY_REP_ROLE = "Allied Representative"
RANKS = ["Associate", "Agent", "Enforcer", "Trustee", "Executive", "Quorum", "Vice-President", "President"]
LEADER_ROLES = ["President", "Vice-President", "Quorum"]
STAFF_ROLES = {"President", "Vice-President", "Quorum", "Executive", "[+] Guild Administrator"}
HERE = os.path.dirname(os.path.abspath(__file__))
WELCOME_BANNER = "banner_welcome.png"
ORDERS_ICON = "icon_orders.png"
STATE_FILE = os.path.join(HERE, "state.json")
NO_PINGS = discord.AllowedMentions.none()

intents = discord.Intents.default()  # includes guild reactions
intents.members = True               # welcome, reaction roles on uncached members
intents.message_content = True       # auto-moderation
bot = commands.Bot(command_prefix=commands.when_mentioned, intents=intents, help_command=None)


# ───────────────────────── helpers ─────────────────────────
def embed(title=None, desc=None, kind="Guild", color=C.BLUE, author=None):
    e = discord.Embed(title=title, description=desc, color=color)
    if author:
        e.set_author(name=author)
    e.set_footer(text=C.footer(kind))
    return e


def role(guild, name):
    return discord.utils.get(guild.roles, name=name)


def chan(guild, key):
    return guild.get_channel(CH[key])


def is_staff(member):
    if not isinstance(member, discord.Member):
        return False
    p = member.guild_permissions
    return p.administrator or p.moderate_members or any(r.name in STAFF_ROLES for r in member.roles)


def rank_at_least(min_role):
    async def predicate(inter: discord.Interaction):
        r = role(inter.guild, min_role)
        if inter.user.guild_permissions.administrator or (r and inter.user.top_role >= r):
            return True
        await inter.response.send_message(f"You need {min_role} or higher for this.", ephemeral=True)
        return False
    return app_commands.check(predicate)


async def log(guild, title, desc, color=C.BLUE, fields=()):
    c = chan(guild, "logs")
    if not c:
        return None
    e = embed(title, desc, "Logs", color)
    for n, v in fields:
        e.add_field(name=n, value=v[:1024] or "—", inline=False)
    try:
        return await c.send(embed=e, allowed_mentions=NO_PINGS)
    except discord.HTTPException:
        return None


async def dm(user, title, text, kind):
    try:
        await user.send(embed=embed(title, text, kind))
    except discord.HTTPException:
        pass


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


# ───────────────────────── rules 規 ─────────────────────────
class RuleButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:rule:(?P<key>\w+)"):
    def __init__(self, key):
        super().__init__(discord.ui.Button(label=C.RULES.get(key, (key,))[0], style=discord.ButtonStyle.primary,
                                           custom_id=f"mushin:rule:{key}"))
        self.key = key

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["key"])

    async def callback(self, inter):
        if self.key not in C.RULES:
            return await inter.response.send_message("That section no longer exists.", ephemeral=True)
        _, title, lines = C.RULES[self.key]
        e = embed(f"__{title}__", C.bullets(lines), "Rules", author=C.RULES_AUTHOR)
        await inter.response.send_message(embed=e, ephemeral=True)


# ───────────────────────── reaction roles (I Acknowledge, Join Mushin) ─────────────────────────
REACT_CACHE = {}  # message id -> (kind, {emoji the bot itself reacted with})


async def reaction_kind(payload):
    if payload.guild_id != GUILD_ID or payload.user_id == bot.user.id:
        return None
    if payload.channel_id not in (CH["rules"], CH["apply"]):
        return None
    hit = REACT_CACHE.get(payload.message_id)
    if hit is None:
        try:
            msg = await bot.get_channel(payload.channel_id).fetch_message(payload.message_id)
        except discord.HTTPException:
            return None
        kind = None
        if msg.author.id == bot.user.id and msg.embeds:
            kind = {C.ACK_TITLE: "ack", C.APPLY_TITLE: "join"}.get(msg.embeds[0].title)
        hit = (kind, {str(r.emoji) for r in msg.reactions if r.me})
        REACT_CACHE[payload.message_id] = hit
    kind, emojis = hit
    return kind if kind and str(payload.emoji) in emojis else None


async def get_member(guild, uid):
    m = guild.get_member(uid)
    if m is None:
        try:
            m = await guild.fetch_member(uid)
        except discord.HTTPException:
            return None
    return m


@bot.event
async def on_raw_reaction_add(payload):
    kind = await reaction_kind(payload)
    if not kind:
        return
    g = bot.get_guild(payload.guild_id)
    m = payload.member or await get_member(g, payload.user_id)
    if m is None or m.bot:
        return
    key = role(g, KEY_ROLE)
    if kind == "ack":
        if key and key not in m.roles:
            await m.add_roles(key, reason="Acknowledged the rules")
            await log(g, "Rules acknowledged", f"{m.mention} received {key.mention}.")
        return
    # join
    if key and key not in m.roles:
        try:
            await bot.get_channel(payload.channel_id).get_partial_message(payload.message_id).remove_reaction(
                payload.emoji, m)
        except discord.HTTPException:
            pass
        return
    if any(r.name in RANKS for r in m.roles):
        return
    assoc = role(g, "Associate")
    if assoc:
        await m.add_roles(assoc, reason="Joined Mushin")
    trav = role(g, "Traveler")
    if trav and trav in m.roles:
        await m.remove_roles(trav, reason="Joined Mushin")
    await log(g, "New guild member", f"{m.mention} joined Mushin as {assoc.mention if assoc else 'Associate'}.")


@bot.event
async def on_raw_reaction_remove(payload):
    if await reaction_kind(payload) != "ack":
        return  # removing the Join Mushin reaction never takes a rank away
    g = bot.get_guild(payload.guild_id)
    m = await get_member(g, payload.user_id)
    key = role(g, KEY_ROLE)
    if m and key and key in m.roles:
        await m.remove_roles(key, reason="Removed rules acknowledgment")
        await log(g, "Rules acknowledgment removed", f"{m.mention} lost {key.mention}.")


# ───────────────────────── roles 選 ─────────────────────────
def category_roles(guild, key):
    """Roles sitting under the category's divider role, top to bottom."""
    label = C.ROLE_CATS[key][1]
    ordered = sorted(guild.roles, key=lambda r: -r.position)
    out, inside = [], False
    for r in ordered:
        if r.name.startswith("━"):
            if inside:
                break
            inside = label in r.name
        elif inside and not r.managed:
            out.append(r)
    return out


class RoleCatButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:rc:(?P<key>\w+):(?P<mx>\d+)"):
    def __init__(self, key, mx):
        super().__init__(discord.ui.Button(label=C.ROLE_CATS.get(key, (key,))[0], style=discord.ButtonStyle.primary,
                                           custom_id=f"mushin:rc:{key}:{mx}"))
        self.key, self.mx = key, int(mx)

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["key"], match["mx"])

    async def callback(self, inter):
        if self.key not in C.ROLE_CATS:
            return await inter.response.send_message("That category no longer exists.", ephemeral=True)
        roles = category_roles(inter.guild, self.key)[:25]
        if not roles:
            return await inter.response.send_message("No roles in this category yet.", ephemeral=True)
        mx = min(self.mx or len(roles), len(roles))
        sel = discord.ui.Select(custom_id=f"mushin:rs:{self.key}:{self.mx}", min_values=0, max_values=mx,
                                placeholder=C.ROLE_CATS[self.key][0],
                                options=[discord.SelectOption(label=r.name, value=str(r.id), default=r in inter.user.roles)
                                         for r in roles])
        view = discord.ui.View(timeout=None)
        view.add_item(RoleSelect(self.key, self.mx, sel))
        note = "pick one" if mx == 1 else f"up to {mx}" if self.mx else "pick any"
        e = embed(f"{C.ROLE_CATS[self.key][0]} • 選", f"• {note.capitalize()}. Clear the menu to remove them all.", "Roles")
        await inter.response.send_message(embed=e, view=view, ephemeral=True)


class RoleSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"mushin:rs:(?P<key>\w+):(?P<mx>\d+)"):
    def __init__(self, key, mx, select=None):
        super().__init__(select or discord.ui.Select(custom_id=f"mushin:rs:{key}:{mx}"))
        self.key = key

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["key"], match["mx"])

    async def callback(self, inter):
        g, m = inter.guild, inter.user
        group = category_roles(g, self.key) if self.key in C.ROLE_CATS else []
        want = {int(v) for v in (inter.data or {}).get("values", [])}
        add = [r for r in group if r.id in want and r not in m.roles]
        remove = [r for r in group if r.id not in want and r in m.roles]
        if remove:
            await m.remove_roles(*remove, reason="Role picker")
        if add:
            await m.add_roles(*add, reason="Role picker")
        now = [r.name for r in group if r.id in want]
        e = embed(f"{C.ROLE_CATS.get(self.key, (self.key,))[0]} • 選",
                  "• Updated: " + (", ".join(now) if now else "none"), "Roles")
        await inter.response.edit_message(embed=e, view=None)
        if add or remove:
            lines = [f"• Added **{r.name}**" for r in add] + [f"• Removed **{r.name}**" for r in remove]
            await dm(m, "Roles Updated", "\n".join(lines) + "\n\nChange them anytime in 選・roles.", "Roles")


# ───────────────────────── information 報 ─────────────────────────
class InfoButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:info:(?P<key>\w+)"):
    def __init__(self, key):
        sec = C.INFO.get(key, (key, C.BLUE))
        style = discord.ButtonStyle.success if sec[1] == C.GREEN else discord.ButtonStyle.primary
        super().__init__(discord.ui.Button(label=sec[0], style=style, custom_id=f"mushin:info:{key}"))
        self.key = key

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["key"])

    async def callback(self, inter):
        if self.key not in C.INFO:
            return await inter.response.send_message("That section no longer exists.", ephemeral=True)
        _, color, title, lines = C.INFO[self.key]
        g = inter.guild
        leaders = []
        for rname in LEADER_ROLES:
            r = role(g, rname)
            if r and r.members:
                leaders.append(f"  {rname}: " + ", ".join(x.mention for x in r.members))
        mentor = role(g, "Mentor")
        text = C.bullets(lines).replace("{leaders}", "\n".join(leaders) or "  To be announced.")
        text = text.replace("{mentor}", mentor.mention if mentor else "Mentor")
        e = embed(f"__{title}__", text, "Information", color, author=C.INFO_AUTHOR)
        await inter.response.send_message(embed=e, ephemeral=True, allowed_mentions=NO_PINGS)


# ───────────────────────── allies 友 / enemies 敵 ─────────────────────────
LISTS = {
    "allies": (C.ALLIES_TITLE, C.ALLIES_LIST, discord.ButtonStyle.primary, "Allies"),
    "enemies": (C.ENEMIES_TITLE, C.ENEMIES_LIST, discord.ButtonStyle.danger, "Enemies"),
}


class EntryButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:entry:(?P<kind>allies|enemies):(?P<log>\d+)"):
    def __init__(self, kind, log_id, label="Entry"):
        super().__init__(discord.ui.Button(label=label[:80], style=LISTS[kind][2],
                                           custom_id=f"mushin:entry:{kind}:{log_id}"))
        self.kind, self.log_id = kind, int(log_id)

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["kind"], match["log"], item.label or "Entry")

    async def callback(self, inter):
        try:
            src = await chan(inter.guild, "logs").fetch_message(self.log_id)
            data = src.embeds[0]
        except (discord.HTTPException, IndexError, AttributeError):
            return await inter.response.send_message("The details for this entry are missing. Ask staff.",
                                                     ephemeral=True)
        e = embed(self.item.label, None, LISTS[self.kind][3], author=LISTS[self.kind][0].split(" • ")[0])
        for f in data.fields:
            e.add_field(name=f.name, value=f.value, inline=False)
        await inter.response.send_message(embed=e, ephemeral=True, allowed_mentions=NO_PINGS)


async def find_panel(channel, title):
    async for msg in channel.history(limit=50):
        if msg.author.id == bot.user.id and msg.embeds and msg.embeds[0].title == title:
            return msg
    return None


async def update_list(guild, kind, name, add_log_id=None):
    """Add (add_log_id set) or remove an entry on the panel. Returns (ok, message, removed_log_id)."""
    title, heading, _, _ = LISTS[kind]
    panel = await find_panel(chan(guild, kind), title)
    if panel is None:
        return False, "Couldn't find the panel.", None
    entries = []  # (label, log id)
    for row in panel.components:
        for c in getattr(row, "children", []):
            m = re.fullmatch(r"mushin:entry:\w+:(\d+)", c.custom_id or "")
            if m:
                entries.append((c.label, int(m[1])))
    match = next((x for x in entries if x[0].lower() == name.lower()[:80]), None)
    removed = None
    if add_log_id:
        if match:
            return False, f"**{name}** is already listed.", None
        if len(entries) >= 25:
            return False, "The panel is full (25 entries). Remove one first.", None
        entries.append((name[:80], add_log_id))
    else:
        if not match:
            return False, f"**{name}** isn't on the list.", None
        entries.remove(match)
        removed = match[1]
    e = panel.embeds[0]
    if panel.attachments:
        e.set_image(url=f"attachment://{panel.attachments[0].filename}")
    base = (e.description or "").split(f"\n\n**{heading}**\n")[0]
    e.description = base + f"\n\n**{heading}**\n" + ("\n".join(f"• {lbl}" for lbl, _ in entries) or "• N/A")
    view = discord.ui.View(timeout=None)
    for lbl, lid in entries:
        view.add_item(EntryButton(kind, lid, lbl))
    await panel.edit(embed=e, view=view, attachments=panel.attachments)
    return True, "", removed


async def rep_members(guild, text):
    out = []
    for uid in {int(x) for x in re.findall(r"<@!?(\d+)>", text or "")}:
        m = await get_member(guild, uid)
        if m:
            out.append(m)
    return out


@bot.tree.command(name="ally", description="Add or remove an allied guild on the allies panel")
@app_commands.describe(action="Add or remove", guild="Guild or group name", details="Guild details",
                       representatives="Their representatives (mention them)")
@app_commands.choices(action=[app_commands.Choice(name="add", value="add"),
                              app_commands.Choice(name="remove", value="remove")])
@rank_at_least("Quorum")
async def ally(inter: discord.Interaction, action: app_commands.Choice[str], guild: str,
               details: str = "", representatives: str = ""):
    await inter.response.defer(ephemeral=True)
    g, rep = inter.guild, role(inter.guild, ALLY_REP_ROLE)
    if action.value == "add":
        src = await log(g, f"Ally added • {guild}", f"By {inter.user.mention}", C.BLUE,
                        [("Details", details or "—"), ("Representatives", representatives or "—")])
        if src is None:
            return await inter.followup.send("Couldn't write the entry to the log channel.", ephemeral=True)
        ok, msg, _ = await update_list(g, "allies", guild, src.id)
        if ok and rep:
            for m in await rep_members(g, representatives):
                await m.add_roles(rep, reason=f"Ally representative for {guild}")
    else:
        ok, msg, old = await update_list(g, "allies", guild)
        if ok:
            reps = ""
            try:
                src = await chan(g, "logs").fetch_message(old)
                reps = next((f.value for f in src.embeds[0].fields if f.name == "Representatives"), "")
            except (discord.HTTPException, IndexError):
                pass
            if rep:
                for m in await rep_members(g, reps):
                    await m.remove_roles(rep, reason=f"Alliance with {guild} removed")
            await log(g, f"Ally removed • {guild}", f"By {inter.user.mention}")
    c = chan(g, "allies")
    await inter.followup.send(f"**{guild}** {'added to' if action.value == 'add' else 'removed from'} {c.mention}."
                              if ok else msg, ephemeral=True)


@bot.tree.command(name="kos", description="Add or remove a Kill-on-Sight target on the enemies panel")
@app_commands.describe(action="Add or remove", target="Player, crew or organization", details="Why they're KoS",
                       representatives="Their representatives or members", bounty="Optional bounty for proof of kill")
@app_commands.choices(action=[app_commands.Choice(name="add", value="add"),
                              app_commands.Choice(name="remove", value="remove")])
@rank_at_least("Executive")
async def kos(inter: discord.Interaction, action: app_commands.Choice[str], target: str, details: str = "",
              representatives: str = "", bounty: str = ""):
    await inter.response.defer(ephemeral=True)
    g = inter.guild
    if action.value == "add":
        fields = [("Details", details or "—"), ("Representatives", representatives or "—")]
        if bounty:
            fields.append(("Bounty", bounty))
        src = await log(g, f"KoS added • {target}", f"By {inter.user.mention}", 0xE5484D, fields)
        if src is None:
            return await inter.followup.send("Couldn't write the entry to the log channel.", ephemeral=True)
        ok, msg, _ = await update_list(g, "enemies", target, src.id)
    else:
        ok, msg, _ = await update_list(g, "enemies", target)
        if ok:
            await log(g, f"KoS removed • {target}", f"By {inter.user.mention}")
    c = chan(g, "enemies")
    await inter.followup.send(f"**{target}** {'added to' if action.value == 'add' else 'removed from'} {c.mention}."
                              if ok else msg, ephemeral=True)


# ───────────────────────── orders 命 ─────────────────────────
class OrderView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Acknowledge", style=discord.ButtonStyle.primary, custom_id="mushin:order_ack")
    async def ack(self, inter, button):
        e = inter.message.embeds[0]
        field = next((f for f in e.fields if f.name.startswith("Acknowledged")), None)
        current = [] if (field is None or field.value == "—") else field.value.split(", ")
        if inter.user.mention in current:
            return await inter.response.send_message("You already acknowledged this order.", ephemeral=True)
        current.append(inter.user.mention)
        e.clear_fields()
        e.add_field(name=f"Acknowledged ({len(current)})", value=", ".join(current)[:1024], inline=False)
        if inter.message.attachments:
            e.set_thumbnail(url=f"attachment://{inter.message.attachments[0].filename}")
        await inter.response.edit_message(embed=e)


@bot.tree.command(name="order", description="Issue an order to guild members")
@app_commands.describe(request="What you're requesting from Mushin (what, where, when)")
@rank_at_least("Executive")
async def order(inter: discord.Interaction, request: str):
    c = chan(inter.guild, "orders")
    e = embed("Order • 命", f"{inter.user.mention} has requested **{request}** from Mushin!", "Orders")
    e.set_thumbnail(url=f"attachment://{ORDERS_ICON}")
    e.add_field(name="Acknowledged (0)", value="—", inline=False)
    f = discord.File(os.path.join(HERE, ORDERS_ICON), filename=ORDERS_ICON)
    await c.send(content="@here", embed=e, file=f, view=OrderView(),
                 allowed_mentions=discord.AllowedMentions(everyone=True, users=False, roles=False))
    await inter.response.send_message(f"Order posted in {c.mention}.", ephemeral=True)
    await log(inter.guild, "Order issued", f"{inter.user.mention}: {request}")


@bot.tree.command(name="unwarn", description="Clear a member's AutoMod strikes")
@rank_at_least("Executive")
async def unwarn(inter: discord.Interaction, member: discord.Member):
    STATE["warns"].pop(str(member.id), None)
    save_state(STATE)
    await inter.response.send_message(f"Cleared AutoMod strikes for {member.mention}.", ephemeral=True)


# ───────────────────────── RELL update pings ─────────────────────────
async def rell_ping(msg):
    r = role(msg.guild, RELL_PING_ROLE)
    if not r:
        return
    try:
        ping = await msg.channel.send(r.mention, allowed_mentions=discord.AllowedMentions(roles=[r]))
        await asyncio.sleep(3)
        await ping.delete()
    except discord.HTTPException:
        pass


# ───────────────────────── auto-moderation ─────────────────────────
INVITE_RE = re.compile(r"(discord\.gg|discord(app)?\.com/invite|dsc\.gg)/\S+", re.I)
SCAM_RE = re.compile(
    r"(free\s*nitro|nitro\s*(gift|giveaway)|steam\s*gift|claim\s*your\s*(robux|nitro)|free\s*robux|"
    r"d[i1l]sc[o0]rd-?(gift|nitro|app)\.(?!com\b)\w+|disc[o0]rd\.(gift|ru|cc|xyz|biz)|"
    r"st[e3]amcommun[i1]ty\.(?!com\b)\w+|steamcomunity|roblox\.com\.\w+|r[o0]bl[o0]x-?(gift|promo)\.\w+|"
    r"grabify|iplogger|2no\.co|bit\.ly/\S*robux)", re.I)
SLUR_RE = re.compile(r"\b(n[i1!]gg(a|er|uh)s?|f[a@]gg?(ot)?s?|r[e3]t[a@]rds?|tr[a@]nn(y|ies)|k[i1]ke|ch[i1]nk|sp[i1]c)\b", re.I)

FLOOD_N, FLOOD_SECS = 6, 7
DUP_N, DUP_SECS = 4, 45
MENTION_LIMIT = 5
CAPS_MIN_LEN, CAPS_RATIO = 16, 0.75
EMOJI_LIMIT = 12
JOIN_RAID_N, JOIN_RAID_SECS = 8, 60

recent = defaultdict(lambda: deque(maxlen=20))
joins = deque(maxlen=50)


async def strike(msg, reason, minutes=None, delete=True):
    m, g = msg.author, msg.guild
    if delete:
        try:
            await msg.delete()
        except discord.HTTPException:
            pass
    now = time.time()
    warns = [w for w in STATE["warns"].get(str(m.id), []) if now - w < 86400] + [now]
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
        await msg.channel.send(f"{m.mention} • {reason}. {action.split(' (')[0]}.", delete_after=8)
    except discord.HTTPException:
        pass
    await log(g, f"AutoMod • {reason}",
              f"**Member**: {m.mention} ({m})\n**Channel**: {msg.channel.mention}\n**Action**: {action}\n"
              f"**Strikes (24h)**: {len(warns)}\n**Content**: {discord.utils.escape_markdown(msg.content[:900]) or '—'}",
              0xE5484D)


@bot.event
async def on_message(msg: discord.Message):
    if not msg.guild or msg.guild.id != GUILD_ID:
        return
    if msg.webhook_id and msg.channel.id == CH["rell_updates"]:
        return await rell_ping(msg)
    if msg.author.bot or is_staff(msg.author):
        return
    text = msg.content or ""
    now = time.time()

    if SCAM_RE.search(text):
        return await strike(msg, "Scam or phishing link", minutes=1440)
    if SLUR_RE.search(text):
        return await strike(msg, "Slurs and hate speech aren't allowed")
    if INVITE_RE.search(text):
        return await strike(msg, "Server invites aren't allowed (Rule Ⅲ)")
    uniq = {u.id for u in msg.mentions if not u.bot} | {r.id for r in msg.role_mentions}
    if msg.mention_everyone or len(uniq) >= MENTION_LIMIT:
        return await strike(msg, "Mass mentions aren't allowed (Rule Ⅲ)", minutes=10)

    q = recent[msg.author.id]
    q.append((now, text.strip().lower()))
    if len([t for t, _ in q if now - t <= FLOOD_SECS]) >= FLOOD_N:
        q.clear()
        try:
            await msg.channel.purge(limit=25, check=lambda x: x.author.id == msg.author.id,
                                    after=dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=FLOOD_SECS + 3))
        except discord.HTTPException:
            pass
        return await strike(msg, "Slow down, that's spam (Rule Ⅲ)", minutes=5, delete=False)
    if text and sum(1 for t, c in q if c == text.strip().lower() and now - t <= DUP_SECS) >= DUP_N:
        q.clear()
        return await strike(msg, "Repeated messages count as spam (Rule Ⅲ)")

    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) >= CAPS_MIN_LEN and sum(ch.isupper() for ch in letters) / len(letters) >= CAPS_RATIO:
        return await strike(msg, "Caps walls aren't allowed (Rule Ⅲ)", minutes=0)
    emo_count = len(re.findall(r"<a?:\w+:\d+>", text)) + sum(1 for ch in text if ord(ch) >= 0x1F300)
    if emo_count >= EMOJI_LIMIT:
        return await strike(msg, "Emoji walls aren't allowed (Rule Ⅲ)", minutes=0)


@bot.event
async def on_message_edit(before, after):
    if after.content != before.content and not after.webhook_id:
        await on_message(after)


# ───────────────────────── welcome 門 & raid watch ─────────────────────────
def welcome_embed(guild):
    key = role(guild, KEY_ROLE)
    desc = C.WELCOME_TEXT.format(rules=f"<#{CH['rules']}>", roles=f"<#{CH['roles']}>", info=f"<#{CH['info']}>",
                                 key=key.mention if key else f"@{KEY_ROLE}")
    e = embed(C.WELCOME_TITLE, desc, "Welcome")
    e.set_image(url=f"attachment://{WELCOME_BANNER}")
    return e


@bot.event
async def on_member_join(m: discord.Member):
    if m.guild.id != GUILD_ID:
        return
    now = time.time()
    joins.append(now)
    recent_joins = [t for t in joins if now - t <= JOIN_RAID_SECS]
    if len(recent_joins) >= JOIN_RAID_N:
        q = role(m.guild, "Quorum")
        await log(m.guild, "Possible raid", f"{len(recent_joins)} joins in the last {JOIN_RAID_SECS}s. "
                  f"{q.mention if q else ''}", 0xE5484D)
    age_days = (dt.datetime.now(dt.timezone.utc) - m.created_at).days
    if age_days < 3:
        await log(m.guild, "New account joined", f"{m.mention} ({m}) • account is {age_days} day(s) old.", 0xF5A524)
    await log(m.guild, "Member joined", f"{m.mention} ({m})")
    c = chan(m.guild, "welcome")
    if c:
        f = discord.File(os.path.join(HERE, WELCOME_BANNER), filename=WELCOME_BANNER)
        await c.send(content=m.mention, embed=welcome_embed(m.guild), file=f,
                     allowed_mentions=discord.AllowedMentions(users=[m], roles=False, everyone=False))


@bot.event
async def on_member_remove(m: discord.Member):
    if m.guild.id == GUILD_ID:
        await log(m.guild, "Member left", f"{m} ({m.id})", 0x8A8F98)


# ───────────────────────── startup ─────────────────────────
@bot.event
async def setup_hook():
    bot.add_dynamic_items(RuleButton, RoleCatButton, RoleSelect, InfoButton, EntryButton)
    bot.add_view(OrderView())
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
