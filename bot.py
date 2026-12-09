"""Transponder Snail — Mushin Guild bot (Rell Seas). v1.1

Rules panel buttons, the I Acknowledge and Join Mushin buttons, role pickers, the information desk,
welcome messages, ally/enemy panels, Rell update pings, auto-moderation, and slash commands:
/ally /kos /order, plus moderation (/purge /warn /warnings /unwarn /timeout /untimeout /kick /ban /unban
/slowmode /lock /unlock /sticky). Panels are posted once over the REST API and edited in place; every
button here is persistent, so they keep working across restarts. Warnings, AutoMod strikes, stickies and
lock records are kept in a pinned state message in 審・void-century, so they survive a wiped disk.
Token comes from the DISCORD_TOKEN environment variable.
"""
import os
import io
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
KEY_ROLE_ID = 1579752546153664572
KEY_ROLE = "Mushin Key"
RELL_PING_ROLE = "[🔔] Rell Updates"
ALLY_REP_ROLE = "Allied Representative"
RANKS = ["Associate", "Agent", "Enforcer", "Trustee", "Executive", "Quorum", "Vice-President", "President"]
STAFF_ROLES = {"President", "Vice-President", "Quorum", "Executive", "[+] Guild Administrator"}
HERE = os.path.dirname(os.path.abspath(__file__))
WELCOME_BANNER = "banner_welcome.png"
ORDERS_ICON = "icon_orders.png"
LIST_BANNERS = {"allies": ("banner_allies.png", "allies_v6.png"), "enemies": ("banner_enemies.png", "enemies_v6.png")}
STATE_FILE = os.path.join(HERE, "state.json")
STATE_TAG = "Transponder Snail state (do not delete)"
STICKY_TITLE = "Mushin's Notice • 貼"
STICKY_DELAY = 5
NO_PINGS = discord.AllowedMentions.none()
PRESENCE = "Waiting for Rell Seas to Release"
PANEL_TITLES = {C.WELCOME_TITLE, C.RULES_TITLE, C.ACK_TITLE, C.APPLY_TITLE, C.ROLES_TITLE, C.INFO_TITLE,
                C.ALLIES_TITLE, C.ENEMIES_TITLE, STICKY_TITLE}
RED, AMBER, GREY = 0xE5484D, 0xF5A524, 0x8A8F98

intents = discord.Intents.default()
intents.members = True               # welcome, role checks on uncached members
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


def key_role(guild):
    return guild.get_role(KEY_ROLE_ID) or role(guild, KEY_ROLE)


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
        u = inter.user
        if u.id == inter.guild.owner_id or u.guild_permissions.administrator or (r and u.top_role >= r):
            return True
        await inter.response.send_message(f"You need {min_role} or higher for this.", ephemeral=True)
        return False
    return app_commands.check(predicate)


def hierarchy_error(inter, target, bot_must_outrank=True):
    """Returns a clear reason the invoker (or the bot) can't act on target, or None."""
    g, u = inter.guild, inter.user
    if not isinstance(target, discord.Member):
        return None
    if target.id == u.id:
        return "You can't use this on yourself."
    if target.id == bot.user.id:
        return "I can't use this on myself."
    if target.id == g.owner_id:
        return "The server owner can't be moderated."
    if u.id != g.owner_id and target.top_role >= u.top_role:
        return f"{target.mention} has a role equal to or higher than yours."
    if bot_must_outrank and target.top_role >= g.me.top_role:
        return f"{target.mention}'s top role is above mine, so I can't do that. Move Transponder Snail's role higher."
    return None


async def log(guild, title, desc, color=C.BLUE, fields=(), ping=None):
    c = chan(guild, "logs")
    if not c:
        return None
    e = embed(title, desc, "Logs", color)
    for n, v in fields:
        e.add_field(name=n, value=(v or "—")[:1024], inline=False)
    try:
        if ping is not None:
            return await c.send(content=ping.mention, embed=e,
                                allowed_mentions=discord.AllowedMentions(roles=[ping], users=False, everyone=False))
        return await c.send(embed=e, allowed_mentions=NO_PINGS)
    except discord.HTTPException:
        return None


async def dm_embed(user, e):
    try:
        await user.send(embed=e)
        return True
    except discord.HTTPException:
        return False


async def get_member(guild, uid):
    m = guild.get_member(uid)
    if m is None:
        try:
            m = await guild.fetch_member(uid)
        except discord.HTTPException:
            return None
    return m


# ───────────────────────── persistent state ─────────────────────────
DEFAULT_STATE = {"warns": {}, "mwarns": {}, "stickies": {}, "locks": {}}


def _merge(s):
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_STATE.items()}
    if isinstance(s, dict):
        for k in DEFAULT_STATE:
            if isinstance(s.get(k), dict):
                out[k] = s[k]
    return out


def load_local():
    try:
        with open(STATE_FILE) as f:
            return _merge(json.load(f))
    except Exception:
        return _merge(None)


STATE = load_local()
STATE_MSG = None
STATE_READY = asyncio.Event()
_save_task = None


async def _pins(channel):
    try:
        return [m async for m in channel.pins(limit=50)]
    except TypeError:  # discord.py < 2.6
        return await channel.pins()


async def load_remote_state():
    global STATE, STATE_MSG
    c = bot.get_channel(CH["logs"])
    msg = None
    if c:
        try:
            for p in await _pins(c):
                if p.author.id == bot.user.id and p.content.startswith(STATE_TAG) and p.attachments:
                    msg = p
                    break
            if msg is None:
                async for p in c.history(limit=500):
                    if p.author.id == bot.user.id and p.content.startswith(STATE_TAG) and p.attachments:
                        msg = p
                        break
        except discord.HTTPException as ex:
            print(f"state: couldn't search void-century ({ex})", flush=True)
    if msg is not None:
        try:
            STATE = _merge(json.loads(await msg.attachments[0].read()))
            STATE_MSG = msg
            print("state: loaded from void-century", flush=True)
        except Exception as ex:
            print(f"state: couldn't read the state message ({ex}); using local copy", flush=True)
            STATE_MSG = msg
    STATE_READY.set()


_dirty = False


async def _flush_state():
    global STATE_MSG, _dirty
    while True:
        await asyncio.sleep(2)
        _dirty = False
        await _write_state()
        if not _dirty:
            return


async def _write_state():
    global STATE_MSG
    data = json.dumps(STATE, separators=(",", ":")).encode()
    try:
        with open(STATE_FILE, "wb") as f:
            f.write(data)
    except Exception:
        pass
    c = bot.get_channel(CH["logs"])
    if not c:
        return
    f = discord.File(io.BytesIO(data), filename="state.json")
    try:
        if STATE_MSG is not None:
            STATE_MSG = await STATE_MSG.edit(attachments=[f])
            return
    except discord.NotFound:
        STATE_MSG = None
        f = discord.File(io.BytesIO(data), filename="state.json")
    except discord.HTTPException as ex:
        print(f"state: save failed ({ex})", flush=True)
        return
    try:
        STATE_MSG = await c.send(STATE_TAG, file=f, allowed_mentions=NO_PINGS)
        try:
            await STATE_MSG.pin(reason="Transponder Snail state")
        except discord.HTTPException:
            pass
    except discord.HTTPException as ex:
        print(f"state: save failed ({ex})", flush=True)


def save_state():
    global _save_task, _dirty
    _dirty = True
    if _save_task and not _save_task.done():
        return  # the running saver loops until nothing is left unsaved
    _save_task = asyncio.get_running_loop().create_task(_flush_state())


async def state_ready():
    try:
        await asyncio.wait_for(STATE_READY.wait(), 30)
    except asyncio.TimeoutError:
        pass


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


# ───────────────────────── I Acknowledge & Join Mushin buttons ─────────────────────────
class AckView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="I Acknowledge", style=discord.ButtonStyle.primary, custom_id="mushin:ack")
    async def ack(self, inter: discord.Interaction, button):
        g, m = inter.guild, inter.user
        key = key_role(g)
        if key is None:
            return await inter.response.send_message("The Mushin Key role is missing. Please contact an Executive.",
                                                     ephemeral=True)
        if key in m.roles:
            return await inter.response.send_message(f"You already have {key.mention}.", ephemeral=True,
                                                     allowed_mentions=NO_PINGS)
        await inter.response.defer()
        try:
            await m.add_roles(key, reason="Acknowledged the rules")
        except discord.HTTPException:
            return await inter.followup.send("I couldn't give you Mushin Key. Please contact an Executive.",
                                             ephemeral=True)
        await log(g, "Rules acknowledged", f"{m.mention} received {key.mention}.")


class JoinView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Join Mushin", style=discord.ButtonStyle.primary, custom_id="mushin:join")
    async def join(self, inter: discord.Interaction, button):
        g, m = inter.guild, inter.user
        key = key_role(g)
        if key and key not in m.roles:
            return await inter.response.send_message(
                f"You need {key.mention} first. Read the rules in <#{CH['rules']}> and press **I Acknowledge**.",
                ephemeral=True, allowed_mentions=NO_PINGS)
        rank = next((r for r in m.roles if r.name in RANKS), None)
        if rank:
            return await inter.response.send_message(f"You're already part of Mushin as {rank.mention}.",
                                                     ephemeral=True, allowed_mentions=NO_PINGS)
        await inter.response.defer()
        assoc, trav = role(g, "Associate"), role(g, "Traveler")
        try:
            if assoc:
                await m.add_roles(assoc, reason="Joined Mushin")
            if trav and trav in m.roles:
                await m.remove_roles(trav, reason="Joined Mushin")
        except discord.HTTPException:
            return await inter.followup.send("I couldn't update your roles. Please contact an Executive.",
                                             ephemeral=True)
        await log(g, "New guild member", f"{m.mention} joined Mushin as {assoc.mention if assoc else 'Associate'}.")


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
        elif inside and not r.managed and r.position > 0 and not r.is_default():  # never @everyone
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
        e = embed(C.ROLES_TITLE, f"**{C.ROLE_CATS[self.key][0]}**\n\n• {note.capitalize()}. "
                  "Clear the menu to remove them all.", "Roles")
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
        await inter.response.defer()  # silent: no confirmation in the channel
        try:
            await inter.delete_original_response()  # close the private picker
        except discord.HTTPException:
            pass
        group = category_roles(g, self.key) if self.key in C.ROLE_CATS else []
        want = {int(v) for v in (inter.data or {}).get("values", [])}
        add = [r for r in group if r.id in want and r not in m.roles]
        remove = [r for r in group if r.id not in want and r in m.roles]
        try:
            if remove:
                await m.remove_roles(*remove, reason="Role picker")
            if add:
                await m.add_roles(*add, reason="Role picker")
        except discord.HTTPException:
            return await inter.followup.send("I couldn't update your roles. Please contact an Executive.",
                                             ephemeral=True)
        if add or remove:
            lines = [f"• Added **{r.name}**" for r in add] + [f"• Removed **{r.name}**" for r in remove]
            await dm_embed(m, embed(C.ROLES_TITLE, "\n".join(lines) + "\n\nChange them anytime in 選・roles.",
                                    "Roles"))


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
        _, color, title, _ = C.INFO[self.key]
        e = embed(f"__{title}__", C.COMING_SOON, "Information", color)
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


def banner_file(kind):
    """The panel's approved v6 banner from the repo, re-uploaded on every edit so it never drops."""
    src, name = LIST_BANNERS[kind]
    path = os.path.join(HERE, src)
    return (discord.File(path, filename=name), name) if os.path.exists(path) else (None, None)


async def update_list(guild, kind, name, add_log_id=None):
    """Add (add_log_id set) or remove an entry on the panel. Returns (ok, message, removed_log_id)."""
    title, heading, _, _ = LISTS[kind]
    panel = await find_panel(chan(guild, kind), title)
    if panel is None:
        return False, "Couldn't find the panel.", None
    entries = []  # (label, log id)
    for row in panel.components:
        for c in getattr(row, "children", []):
            m = re.fullmatch(r"mushin:entry:\w+:(\d+)", getattr(c, "custom_id", None) or "")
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
    base = (e.description or "").split(f"\n\n**{heading}**\n")[0]
    e.description = base + f"\n\n**{heading}**\n" + ("\n".join(f"• {lbl}" for lbl, _ in entries) or "• N/A")
    view = discord.ui.View(timeout=None)
    for lbl, lid in entries:
        view.add_item(EntryButton(kind, lid, lbl))
    f, fname = banner_file(kind)
    if f is not None:
        e.set_image(url=f"attachment://{fname}")
        await panel.edit(embed=e, view=view, attachments=[f])
    else:
        await panel.edit(embed=e, view=view)  # leaves the current attachments untouched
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
        src = await log(g, f"KoS added • {target}", f"By {inter.user.mention}", RED, fields)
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
ORDER_TITLE = "Mushin's Order • 命"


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
    e = embed(ORDER_TITLE, f"{inter.user.mention} has requested **{request}** from Mushin!", "Orders")
    e.set_thumbnail(url=f"attachment://{ORDERS_ICON}")
    e.add_field(name="Acknowledged (0)", value="—", inline=False)
    f = discord.File(os.path.join(HERE, ORDERS_ICON), filename=ORDERS_ICON)
    await c.send(content="@here", embed=e, file=f, view=OrderView(),
                 allowed_mentions=discord.AllowedMentions(everyone=True, users=False, roles=False))
    await inter.response.send_message(f"Order posted in {c.mention}.", ephemeral=True)
    await log(inter.guild, "Order issued", f"{inter.user.mention}: {request}")


# ───────────────────────── moderation ─────────────────────────
DUR_RE = re.compile(r"(\d+)\s*(w|d|h|m|s)?", re.I)
DUR_UNIT = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1, None: 60}


def parse_duration(text):
    text = (text or "").strip().lower()
    if not text or not re.fullmatch(r"(\s*\d+\s*[wdhms]?\s*)+", text):
        return None
    secs = sum(int(n) * DUR_UNIT[(u or None) and u.lower()] for n, u in DUR_RE.findall(text))
    return dt.timedelta(seconds=secs) if secs > 0 else None


def fmt_delta(d):
    s = int(d.total_seconds())
    parts = []
    for n, u in ((86400, "d"), (3600, "h"), (60, "m"), (1, "s")):
        if s >= n:
            parts.append(f"{s // n}{u}")
            s %= n
    return " ".join(parts) or "0s"


def mod_notice(title, text):
    return embed(title, text, "Moderation", RED)


def guild_warns(uid):
    return STATE["mwarns"].setdefault(str(uid), [])


@bot.tree.command(name="purge", description="Delete recent messages in this channel")
@app_commands.describe(amount="How many messages (1-100)", user="Only delete this member's messages")
@rank_at_least("Executive")
async def purge(inter: discord.Interaction, amount: app_commands.Range[int, 1, 100], user: discord.Member = None):
    ch = inter.channel
    if not isinstance(ch, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
        return await inter.response.send_message("This channel can't be purged.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    count = 0

    def check(m):
        nonlocal count
        if count >= amount or m.pinned:
            return False
        if m.author.id == bot.user.id and m.embeds and m.embeds[0].title in PANEL_TITLES:
            return False  # never purge a panel or a sticky
        if user is not None and m.author.id != user.id:
            return False
        count += 1
        return True

    try:
        deleted = await ch.purge(limit=500 if user else min(amount + 50, 200), check=check,
                                 reason=f"/purge by {inter.user}")
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't delete messages: {ex.text or ex}", ephemeral=True)
    await inter.followup.send(f"Deleted {len(deleted)} message(s).", ephemeral=True)
    await log(inter.guild, "Purge", f"**By**: {inter.user.mention}\n**Channel**: {ch.mention}\n"
              f"**Deleted**: {len(deleted)}" + (f"\n**From**: {user.mention}" if user else ""), AMBER)


@bot.tree.command(name="warn", description="Warn a member")
@app_commands.describe(member="Who to warn", reason="Why")
@rank_at_least("Executive")
async def warn(inter: discord.Interaction, member: discord.Member, reason: str):
    err = "Bots can't be warned." if member.bot else hierarchy_error(inter, member, bot_must_outrank=False)
    if err:
        return await inter.response.send_message(err, ephemeral=True, allowed_mentions=NO_PINGS)
    await inter.response.defer(ephemeral=True)
    await state_ready()
    ws = guild_warns(member.id)
    ws.append({"r": reason[:500], "by": inter.user.id, "t": int(time.time())})
    n = len(ws)
    save_state()
    dmed = await dm_embed(member, mod_notice("Mushin's Warning • 警",
                                             f"You were warned in Mushin.\n\n• **Reason**: {reason}\n\n"
                                             f"• **Warnings**: {n}"))
    extra = ""
    if n == 3:
        if hierarchy_error(inter, member) is None:
            try:
                await member.timeout(dt.timedelta(hours=1), reason="3 warnings")
                extra = " They reached 3 warnings and were timed out for 1 hour."
                await log(inter.guild, "Auto timeout • 3 warnings", f"{member.mention} timed out for 1h.", RED)
            except discord.HTTPException:
                extra = " They reached 3 warnings, but the automatic timeout failed."
        else:
            extra = " They reached 3 warnings, but I can't time them out (role order)."
    await inter.followup.send(f"Warned {member.mention} ({n} warning{'s' if n != 1 else ''})."
                              f"{'' if dmed else ' Their DMs are closed.'}{extra}", ephemeral=True,
                              allowed_mentions=NO_PINGS)
    await log(inter.guild, "Warning", f"**Member**: {member.mention} ({member})\n**By**: {inter.user.mention}\n"
              f"**Reason**: {reason}\n**Warnings**: {n}", AMBER)
    if n >= 5:
        q = role(inter.guild, "Quorum")
        await log(inter.guild, f"{n} warnings • decision needed",
                  f"{member.mention} ({member}) now has {n} warnings. Quorum, please decide on a kick or ban.",
                  RED, ping=q)


@bot.tree.command(name="warnings", description="Show a member's warnings")
@app_commands.describe(member="Whose warnings")
@rank_at_least("Executive")
async def warnings(inter: discord.Interaction, member: discord.Member):
    await state_ready()
    ws = STATE["mwarns"].get(str(member.id), [])
    now = time.time()
    strikes = [t for t in STATE["warns"].get(str(member.id), []) if now - t < 86400]
    lines = [f"**{i}.** {w['r']} • by <@{w['by']}> • <t:{w['t']}:R>" for i, w in enumerate(ws, 1)]
    text = "\n\n".join(lines) or "No warnings."
    text += f"\n\n**AutoMod strikes (24h)**: {len(strikes)}"
    e = embed(f"Warnings • {member.display_name}", text[:4000], "Moderation", AMBER)
    await inter.response.send_message(embed=e, ephemeral=True, allowed_mentions=NO_PINGS)


@bot.tree.command(name="unwarn", description="Clear a member's warnings and AutoMod strikes")
@app_commands.describe(member="Whose warnings to clear")
@rank_at_least("Executive")
async def unwarn(inter: discord.Interaction, member: discord.Member):
    await state_ready()
    n = len(STATE["mwarns"].pop(str(member.id), []))
    s = len(STATE["warns"].pop(str(member.id), []))
    save_state()
    await inter.response.send_message(f"Cleared {n} warning(s) and {s} AutoMod strike(s) for {member.mention}.",
                                      ephemeral=True, allowed_mentions=NO_PINGS)
    await log(inter.guild, "Warnings cleared", f"**Member**: {member.mention}\n**By**: {inter.user.mention}\n"
              f"**Cleared**: {n} warning(s), {s} AutoMod strike(s)")


@bot.tree.command(name="timeout", description="Time out a member")
@app_commands.describe(member="Who", duration="e.g. 10m, 1h, 2d (max 28d)", reason="Why")
@rank_at_least("Executive")
async def timeout_cmd(inter: discord.Interaction, member: discord.Member, duration: str, reason: str):
    err = hierarchy_error(inter, member)
    if err:
        return await inter.response.send_message(err, ephemeral=True, allowed_mentions=NO_PINGS)
    d = parse_duration(duration)
    if d is None:
        return await inter.response.send_message("Use a duration like 10m, 1h or 2d.", ephemeral=True)
    if d > dt.timedelta(days=28):
        return await inter.response.send_message("A timeout can't be longer than 28 days.", ephemeral=True)
    if member.guild_permissions.administrator:
        return await inter.response.send_message("Members with Administrator can't be timed out.", ephemeral=True)
    try:
        await member.timeout(d, reason=f"{inter.user}: {reason}")
    except discord.HTTPException as ex:
        return await inter.response.send_message(f"Timeout failed: {ex.text or ex}", ephemeral=True)
    await inter.response.send_message(f"Timed out {member.mention} for {fmt_delta(d)}.", ephemeral=True,
                                      allowed_mentions=NO_PINGS)
    await dm_embed(member, mod_notice("Mushin's Timeout • 警", f"You were timed out in Mushin for {fmt_delta(d)}."
                                      f"\n\n• **Reason**: {reason}"))
    await log(inter.guild, "Timeout", f"**Member**: {member.mention} ({member})\n**By**: {inter.user.mention}\n"
              f"**Duration**: {fmt_delta(d)}\n**Reason**: {reason}", RED)


@bot.tree.command(name="untimeout", description="Remove a member's timeout")
@app_commands.describe(member="Who")
@rank_at_least("Executive")
async def untimeout(inter: discord.Interaction, member: discord.Member):
    err = hierarchy_error(inter, member)
    if err:
        return await inter.response.send_message(err, ephemeral=True, allowed_mentions=NO_PINGS)
    if not member.is_timed_out():
        return await inter.response.send_message(f"{member.mention} isn't timed out.", ephemeral=True,
                                                 allowed_mentions=NO_PINGS)
    try:
        await member.timeout(None, reason=f"Untimeout by {inter.user}")
    except discord.HTTPException as ex:
        return await inter.response.send_message(f"Couldn't remove the timeout: {ex.text or ex}", ephemeral=True)
    await inter.response.send_message(f"Removed the timeout for {member.mention}.", ephemeral=True,
                                      allowed_mentions=NO_PINGS)
    await log(inter.guild, "Timeout removed", f"**Member**: {member.mention}\n**By**: {inter.user.mention}")


@bot.tree.command(name="kick", description="Kick a member")
@app_commands.describe(member="Who", reason="Why")
@rank_at_least("Executive")
async def kick(inter: discord.Interaction, member: discord.Member, reason: str):
    err = hierarchy_error(inter, member)
    if err:
        return await inter.response.send_message(err, ephemeral=True, allowed_mentions=NO_PINGS)
    await inter.response.defer(ephemeral=True)
    await dm_embed(member, mod_notice("Mushin's Kick • 警", f"You were kicked from Mushin.\n\n• **Reason**: {reason}"))
    try:
        await member.kick(reason=f"{inter.user}: {reason}")
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Kick failed: {ex.text or ex}", ephemeral=True)
    await inter.followup.send(f"Kicked {member}.", ephemeral=True)
    await log(inter.guild, "Kick", f"**Member**: {member} ({member.id})\n**By**: {inter.user.mention}\n"
              f"**Reason**: {reason}", RED)


@bot.tree.command(name="ban", description="Ban a member (Quorum)")
@app_commands.describe(member="Who", reason="Why", delete_days="Delete their messages from the last 0-7 days")
@rank_at_least("Quorum")
async def ban(inter: discord.Interaction, member: discord.Member, reason: str,
              delete_days: app_commands.Range[int, 0, 7] = 0):
    err = hierarchy_error(inter, member)
    if err:
        return await inter.response.send_message(err, ephemeral=True, allowed_mentions=NO_PINGS)
    await inter.response.defer(ephemeral=True)
    await dm_embed(member, mod_notice("Mushin's Ban • 警", f"You were banned from Mushin.\n\n• **Reason**: {reason}"))
    try:
        await inter.guild.ban(member, reason=f"{inter.user}: {reason}", delete_message_seconds=delete_days * 86400)
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Ban failed: {ex.text or ex}", ephemeral=True)
    await inter.followup.send(f"Banned {member}.", ephemeral=True)
    await log(inter.guild, "Ban", f"**Member**: {member} ({member.id})\n**By**: {inter.user.mention}\n"
              f"**Reason**: {reason}\n**Messages deleted**: last {delete_days} day(s)", RED)


@bot.tree.command(name="unban", description="Unban a user by ID (Quorum)")
@app_commands.describe(user_id="The banned user's ID")
@rank_at_least("Quorum")
async def unban(inter: discord.Interaction, user_id: str):
    if not user_id.strip().isdigit():
        return await inter.response.send_message("That isn't a user ID (numbers only).", ephemeral=True)
    uid = int(user_id.strip())
    try:
        entry = await inter.guild.fetch_ban(discord.Object(id=uid))
    except discord.NotFound:
        return await inter.response.send_message("That user isn't banned.", ephemeral=True)
    except discord.HTTPException as ex:
        return await inter.response.send_message(f"Couldn't check the ban list: {ex.text or ex}", ephemeral=True)
    try:
        await inter.guild.unban(entry.user, reason=f"Unban by {inter.user}")
    except discord.HTTPException as ex:
        return await inter.response.send_message(f"Unban failed: {ex.text or ex}", ephemeral=True)
    await inter.response.send_message(f"Unbanned {entry.user}.", ephemeral=True)
    await log(inter.guild, "Unban", f"**User**: {entry.user} ({uid})\n**By**: {inter.user.mention}")


@bot.tree.command(name="slowmode", description="Set slowmode for a channel (0 turns it off)")
@app_commands.describe(seconds="0-21600 seconds", channel="Defaults to this channel")
@rank_at_least("Executive")
async def slowmode(inter: discord.Interaction, seconds: app_commands.Range[int, 0, 21600],
                   channel: discord.TextChannel = None):
    ch = channel or inter.channel
    if not isinstance(ch, discord.TextChannel):
        return await inter.response.send_message("Pick a text channel.", ephemeral=True)
    try:
        await ch.edit(slowmode_delay=seconds, reason=f"/slowmode by {inter.user}")
    except discord.HTTPException as ex:
        return await inter.response.send_message(f"Couldn't set slowmode: {ex.text or ex}", ephemeral=True)
    await inter.response.send_message(f"Slowmode in {ch.mention} is {'off' if not seconds else f'{seconds}s'}.",
                                      ephemeral=True)
    await log(inter.guild, "Slowmode", f"**Channel**: {ch.mention}\n**By**: {inter.user.mention}\n"
              f"**Delay**: {seconds}s")


async def set_lock(inter, channel, lock):
    ch = channel or inter.channel
    if not isinstance(ch, discord.TextChannel):
        return await inter.response.send_message("Pick a text channel.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    await state_ready()
    g = inter.guild
    targets = [t for t in (g.default_role, key_role(g)) if t is not None]
    rec = STATE["locks"].get(str(ch.id))
    try:
        if lock:
            if rec is not None:
                return await inter.followup.send(f"{ch.mention} is already locked.", ephemeral=True)
            rec = {}
            for t in targets:
                ow = ch.overwrites_for(t)
                rec[str(t.id)] = ow.send_messages
                ow.send_messages = False
                await ch.set_permissions(t, overwrite=ow, reason=f"/lock by {inter.user}")
            STATE["locks"][str(ch.id)] = rec
        else:
            if rec is None and all(ch.overwrites_for(t).send_messages is not False for t in targets):
                return await inter.followup.send(f"{ch.mention} isn't locked.", ephemeral=True)
            rec = rec or {}
            for t in targets:
                ow = ch.overwrites_for(t)
                ow.send_messages = rec.get(str(t.id))
                await ch.set_permissions(t, overwrite=None if ow.is_empty() else ow, reason=f"/unlock by {inter.user}")
            STATE["locks"].pop(str(ch.id), None)
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't change the channel: {ex.text or ex}", ephemeral=True)
    save_state()
    word = "locked" if lock else "unlocked"
    try:
        await ch.send(embed=embed("Mushin's Lockdown • 封", f"• This channel has been **{word}** by staff.",
                                  "Moderation", RED if lock else C.BLUE), allowed_mentions=NO_PINGS)
    except discord.HTTPException:
        pass
    await inter.followup.send(f"{ch.mention} {word}.", ephemeral=True)
    await log(g, f"Channel {word}", f"**Channel**: {ch.mention}\n**By**: {inter.user.mention}", RED if lock else C.BLUE)


@bot.tree.command(name="lock", description="Stop members from sending messages in a channel")
@app_commands.describe(channel="Defaults to this channel")
@rank_at_least("Executive")
async def lock(inter: discord.Interaction, channel: discord.TextChannel = None):
    await set_lock(inter, channel, True)


@bot.tree.command(name="unlock", description="Let members send messages in a locked channel again")
@app_commands.describe(channel="Defaults to this channel")
@rank_at_least("Executive")
async def unlock(inter: discord.Interaction, channel: discord.TextChannel = None):
    await set_lock(inter, channel, False)


# ───────────────────────── sticky messages ─────────────────────────
STICKY_LAST = {}   # channel id -> message id of the current sticky
STICKY_TASKS = {}  # channel id -> pending repost task


def sticky_embed(text):
    return embed(STICKY_TITLE, text, "Sticky")


async def repost_sticky(channel, delay=STICKY_DELAY):
    try:
        await asyncio.sleep(delay)
        text = STATE["stickies"].get(str(channel.id))
        if not text:
            return
        old = STICKY_LAST.get(channel.id)
        new = await channel.send(embed=sticky_embed(text), allowed_mentions=NO_PINGS)
        STICKY_LAST[channel.id] = new.id
        if old:
            try:
                await channel.get_partial_message(old).delete()
            except discord.HTTPException:
                pass
    except asyncio.CancelledError:
        pass
    except discord.HTTPException as ex:
        print(f"sticky: repost failed in {channel.id} ({ex})", flush=True)


def schedule_sticky(channel, delay=STICKY_DELAY):
    t = STICKY_TASKS.get(channel.id)
    if t and not t.done():
        t.cancel()
    STICKY_TASKS[channel.id] = asyncio.get_running_loop().create_task(repost_sticky(channel, delay))


def is_sticky_msg(msg):
    return msg.author.id == bot.user.id and msg.embeds and msg.embeds[0].title == STICKY_TITLE


sticky = app_commands.Group(name="sticky", description="Keep a message at the bottom of a channel")


@sticky.command(name="set", description="Set this channel's sticky message")
@app_commands.describe(message="The text to keep at the bottom of this channel")
@rank_at_least("Executive")
async def sticky_set(inter: discord.Interaction, message: str):
    ch = inter.channel
    if not isinstance(ch, discord.TextChannel):
        return await inter.response.send_message("Stickies work in text channels only.", ephemeral=True)
    await state_ready()
    STATE["stickies"][str(ch.id)] = message.replace("\\n", "\n")[:4000]
    save_state()
    await inter.response.send_message(f"Sticky set in {ch.mention}.", ephemeral=True)
    schedule_sticky(ch, 0)
    await log(inter.guild, "Sticky set", f"**Channel**: {ch.mention}\n**By**: {inter.user.mention}",
              fields=[("Message", message)])


@sticky.command(name="remove", description="Remove this channel's sticky message")
@rank_at_least("Executive")
async def sticky_remove(inter: discord.Interaction):
    ch = inter.channel
    await state_ready()
    if STATE["stickies"].pop(str(ch.id), None) is None:
        return await inter.response.send_message("This channel has no sticky.", ephemeral=True)
    save_state()
    t = STICKY_TASKS.pop(ch.id, None)
    if t and not t.done():
        t.cancel()
    old = STICKY_LAST.pop(ch.id, None)
    if old:
        try:
            await ch.get_partial_message(old).delete()
        except discord.HTTPException:
            pass
    await inter.response.send_message(f"Sticky removed from {ch.mention}.", ephemeral=True)
    await log(inter.guild, "Sticky removed", f"**Channel**: {ch.mention}\n**By**: {inter.user.mention}")


bot.tree.add_command(sticky)


@bot.tree.error
async def on_app_command_error(inter: discord.Interaction, error):
    if isinstance(error, app_commands.CheckFailure):
        return  # the check already answered privately
    print(f"command error in /{inter.command.qualified_name if inter.command else '?'}: "
          f"{type(error).__name__}: {error}", flush=True)
    msg = "Something went wrong with that command. Please try again or contact staff."
    try:
        if inter.response.is_done():
            await inter.followup.send(msg, ephemeral=True)
        else:
            await inter.response.send_message(msg, ephemeral=True)
    except discord.HTTPException:
        pass


# ───────────────────────── Rell update pings ─────────────────────────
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
    save_state()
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
              RED)


@bot.event
async def on_message(msg: discord.Message, edited=False):
    if not msg.guild or msg.guild.id != GUILD_ID:
        return
    if not edited and str(msg.channel.id) in STATE["stickies"] and msg.id != STICKY_LAST.get(msg.channel.id) \
            and not is_sticky_msg(msg):
        schedule_sticky(msg.channel)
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
    if edited:
        return  # flood/duplicate/caps checks only apply to new messages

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
        await on_message(after, edited=True)


# ───────────────────────── welcome 門 & raid watch ─────────────────────────
def welcome_embed(guild):
    key = key_role(guild)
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
        await log(m.guild, "Possible raid", f"{len(recent_joins)} joins in the last {JOIN_RAID_SECS}s.", RED, ping=q)
    age_days = (dt.datetime.now(dt.timezone.utc) - m.created_at).days
    if age_days < 3:
        await log(m.guild, "New account joined", f"{m.mention} ({m}) • account is {age_days} day(s) old.", AMBER)
    await log(m.guild, "Member joined", f"{m.mention} ({m})")
    c = chan(m.guild, "welcome")
    if c:
        f = discord.File(os.path.join(HERE, WELCOME_BANNER), filename=WELCOME_BANNER)
        await c.send(content=m.mention, embed=welcome_embed(m.guild), file=f,
                     allowed_mentions=discord.AllowedMentions(users=[m], roles=False, everyone=False))


@bot.event
async def on_member_remove(m: discord.Member):
    if m.guild.id == GUILD_ID:
        await log(m.guild, "Member left", f"{m} ({m.id})", GREY)


# ───────────────────────── startup ─────────────────────────
_started = False


@bot.event
async def setup_hook():
    bot.add_dynamic_items(RuleButton, RoleCatButton, RoleSelect, InfoButton, EntryButton)
    bot.add_view(OrderView())
    bot.add_view(AckView())
    bot.add_view(JoinView())
    g = discord.Object(id=GUILD_ID)
    bot.tree.copy_global_to(guild=g)
    synced = await bot.tree.sync(guild=g)
    print("synced guild commands: " + ", ".join(sorted(c.name for c in synced)), flush=True)
    bot.tree.clear_commands(guild=None)
    await bot.tree.sync()


async def restore_stickies():
    for cid, _ in list(STATE["stickies"].items()):
        ch = bot.get_channel(int(cid))
        if ch is None:
            continue
        last = None
        try:
            async for m in ch.history(limit=50):
                if is_sticky_msg(m):
                    last = m
                    break
        except discord.HTTPException:
            pass
        if last:
            STICKY_LAST[ch.id] = last.id
        else:
            schedule_sticky(ch, 0)


@bot.event
async def on_ready():
    global _started
    await bot.change_presence(activity=discord.CustomActivity(name=PRESENCE))
    if not _started:
        _started = True
        await load_remote_state()
        await restore_stickies()
    print(f"READY as {bot.user} ({bot.user.id})", flush=True)


if __name__ == "__main__":
    bot.run(os.environ["DISCORD_TOKEN"])
