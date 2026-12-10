"""Transponder Snail — Mushin Guild bot (Rell Seas). v1.2.1

Rules panel buttons, the I Acknowledge and Join Mushin buttons, role pickers, the information desk,
welcome messages, ally/enemy panels, Rell update pings, auto-moderation, and slash commands:
/ally /kos /order, plus moderation (/purge /warn /warnings /unwarn /timeout /untimeout /kick /ban /unban
/slowmode /lock /unlock /sticky). Panels are posted once over the REST API and edited in place; every
button here is persistent, so they keep working across restarts. Warnings, AutoMod strikes, stickies and
lock records are kept in a pinned state message in 審・void-century, so they survive a wiped disk.
v1.2: /lock silences every role below Executive (only Executive and above can still talk) and /unlock restores
the exact earlier overwrites from a snapshot in the state message; full server logging to 審・void-century
(channels, roles, members, moderation done anywhere, messages, server settings, emoji/stickers/webhooks/invites,
AutoMod) built on the audit log, batched so it never spams.
Token comes from the DISCORD_TOKEN environment variable.
"""
import os
import io
import sys
import urllib.request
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
LOG_VERSION = "v1.2"  # log embeds; panels stay on C.VERSION
EXEC_ROLE_ID = 1567852160526323832
LOCK_PERMS = ("send_messages", "send_messages_in_threads", "add_reactions")

SAFE_INTENTS = os.environ.get("MUSHIN_SAFE_INTENTS") == "1"  # set when a privileged intent is off in the portal
intents = discord.Intents.default()  # includes guilds, moderation (audit log), emojis, webhooks, invites, AutoMod
intents.members = not SAFE_INTENTS          # welcome, join/leave logs, role checks on uncached members
intents.message_content = not SAFE_INTENTS  # auto-moderation, message edit/delete logs
bot = commands.Bot(command_prefix=commands.when_mentioned, intents=intents, help_command=None, max_messages=5000)


# ───────────────────────── helpers ─────────────────────────
def embed(title=None, desc=None, kind="Guild", color=C.BLUE, author=None):
    e = discord.Embed(title=title, description=desc, color=color)
    if author:
        e.set_author(name=author)
    e.set_footer(text=f"Mushin • Logs • {LOG_VERSION}" if kind == "Logs" else C.footer(kind))
    return e


def role(guild, name):
    return discord.utils.get(guild.roles, name=name)


def is_rank(guild, r):
    """Associate or above on the ladder, by position, so renamed rank roles (Vice President) still count."""
    assoc = role(guild, "Associate")
    if assoc is None or not isinstance(r, discord.Role):
        return isinstance(r, discord.Role) and r.name in RANKS
    return r.position >= assoc.position and not r.managed and not r.name.startswith("━")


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
        rank = next((r for r in m.roles if is_rank(g, r)), None)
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


def exec_role(guild):
    return role(guild, "Executive") or guild.get_role(EXEC_ROLE_ID)


def speaks_when_locked(guild, target, exe):
    """Executive and above (and anyone with Administrator) keep talking in a locked channel."""
    if isinstance(target, discord.Role):
        return target.permissions.administrator or (exe is not None and target >= exe)
    if isinstance(target, discord.Member):
        return (target.id == guild.owner_id or target.guild_permissions.administrator
                or (exe is not None and target.top_role >= exe))
    return False


def ow_snapshot(channel, target):
    """The target's exact overwrite in the channel, or None when it has none."""
    ow = channel.overwrites.get(target)
    if ow is None:
        return {"t": "m" if isinstance(target, discord.Member) else "r", "absent": True}
    allow, deny = ow.pair()
    return {"t": "m" if isinstance(target, discord.Member) else "r", "a": allow.value, "d": deny.value}


async def resolve_target(guild, tid, kind):
    if kind == "m":
        return await get_member(guild, int(tid))
    return guild.get_role(int(tid))


async def set_lock(inter, channel, lock):
    ch = channel or inter.channel
    if not isinstance(ch, discord.TextChannel):
        return await inter.response.send_message("Pick a text channel.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    await state_ready()
    g = inter.guild
    rec = STATE["locks"].get(str(ch.id))
    try:
        if lock:
            if rec is not None:
                return await inter.followup.send(f"{ch.mention} is already locked.", ephemeral=True)
            exe = exec_role(g)
            if exe is None:
                return await inter.followup.send("I couldn't find the Executive role, so I didn't lock anything.",
                                                 ephemeral=True)
            plan, snap = [], {}
            targets = [g.default_role] + [t for t in ch.overwrites if t != g.default_role]
            for t in targets:
                if not isinstance(t, (discord.Role, discord.Member)) or speaks_when_locked(g, t, exe):
                    continue
                snap[str(t.id)] = ow_snapshot(ch, t)
                ow = ch.overwrites_for(t)
                for p in LOCK_PERMS:
                    setattr(ow, p, False)
                plan.append((t, ow))
            if not exe.permissions.administrator:  # Executive keeps its voice even with @everyone denied
                snap[str(exe.id)] = ow_snapshot(ch, exe)
                ow = ch.overwrites_for(exe)
                for p in LOCK_PERMS:
                    setattr(ow, p, True)
                plan.append((exe, ow))
            STATE["locks"][str(ch.id)] = {"v": 2, "snap": snap, "by": inter.user.id, "t": int(time.time())}
            save_state()  # snapshot saved before anything changes, so /unlock can always restore it
            for t, ow in plan:
                await ch.set_permissions(t, overwrite=ow, reason=f"/lock by {inter.user}")
        else:
            if rec is None:
                targets = [t for t in (g.default_role, key_role(g)) if t is not None]
                if all(ch.overwrites_for(t).send_messages is not False for t in targets):
                    return await inter.followup.send(f"{ch.mention} isn't locked.", ephemeral=True)
                for t in targets:  # locked by hand: lift the send deny on @everyone and Mushin Key
                    ow = ch.overwrites_for(t)
                    ow.send_messages = None
                    await ch.set_permissions(t, overwrite=None if ow.is_empty() else ow,
                                             reason=f"/unlock by {inter.user}")
            elif isinstance(rec, dict) and rec.get("v") == 2:
                for tid, old in rec["snap"].items():
                    t = await resolve_target(g, tid, old.get("t"))
                    if t is None:
                        continue  # role or member is gone
                    if old.get("absent"):
                        await ch.set_permissions(t, overwrite=None, reason=f"/unlock by {inter.user}")
                    else:
                        ow = discord.PermissionOverwrite.from_pair(discord.Permissions(old["a"]),
                                                                   discord.Permissions(old["d"]))
                        await ch.set_permissions(t, overwrite=ow, reason=f"/unlock by {inter.user}")
            else:  # v1.1 record: {target id: previous send_messages}
                for tid, prev in rec.items():
                    t = g.get_role(int(tid))
                    if t is None:
                        continue
                    ow = ch.overwrites_for(t)
                    ow.send_messages = prev
                    await ch.set_permissions(t, overwrite=None if ow.is_empty() else ow,
                                             reason=f"/unlock by {inter.user}")
            STATE["locks"].pop(str(ch.id), None)
    except discord.HTTPException as ex:
        save_state()
        return await inter.followup.send(f"Couldn't change the channel: {ex.text or ex}", ephemeral=True)
    save_state()
    word = "locked" if lock else "unlocked"
    try:
        await ch.send(embed=embed("Mushin's Lockdown • 封", f"• This channel has been **{word}** by staff.",
                                  "Moderation", RED if lock else C.BLUE), allowed_mentions=NO_PINGS)
    except discord.HTTPException:
        pass
    await inter.followup.send(f"{ch.mention} {word}." + (" Only Executive and above can talk here now." if lock else
                                                         " Permissions are back exactly as they were."),
                              ephemeral=True)
    await log(g, f"Channel {word}", f"**Channel**: {ch.mention}\n**By**: {inter.user.mention}"
              + ("\n**Who can talk**: Executive and above" if lock else ""), RED if lock else C.BLUE)


@bot.tree.command(name="lock", description="Only Executive and above can talk in a channel")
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
            BOT_DELETED.append(old)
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
        BOT_DELETED.append(old)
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
        BOT_DELETED.append(msg.id)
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
    trav = role(m.guild, "Traveler")
    if trav is not None and not m.bot and trav not in m.roles and not any(is_rank(m.guild, r) for r in m.roles):
        try:  # everyone starts as a Traveler until they press Join Mushin
            await m.add_roles(trav, reason="New member: Traveler")
        except discord.HTTPException as ex:
            print(f"join: couldn't give Traveler to {m.id} ({ex})", flush=True)
    created, age_days = account_age(m)
    qlog(log_embed("Member joined" + (" • new account" if age_days < 3 else ""), None, AMBER if age_days < 3 else GREEN,
                   [("Member", f"{m.mention} ({m})"), ("Account created", created),
                    ("Members now", str(m.guild.member_count or "?"))]))
    c = chan(m.guild, "welcome")
    if c:
        f = discord.File(os.path.join(HERE, WELCOME_BANNER), filename=WELCOME_BANNER)
        await c.send(content=m.mention, embed=welcome_embed(m.guild), file=f,
                     allowed_mentions=discord.AllowedMentions(users=[m], roles=False, everyone=False))


@bot.event
async def on_member_remove(m: discord.Member):
    if m.guild.id != GUILD_ID:
        return
    created, _ = account_age(m)
    roles = [r.mention for r in sorted(m.roles, key=lambda r: -r.position) if not r.is_default()]
    fields = [("Member", f"{m.mention} ({m})"), ("Account created", created)]
    if m.joined_at:
        fields.append(("Joined", f"<t:{int(m.joined_at.timestamp())}:R>"))
    fields.append(("Roles", ", ".join(roles)[:1024] or "none"))
    qlog(log_embed("Member left", None, GREY, fields))


# ───────────────────────── server logs 審 (v1.2) ─────────────────────────
# Everything here goes to 審・void-century through one queue: embeds that land together are sent as one message
# (up to 10 embeds, under Discord's 6000-character limit), and noisy events are gathered into one summary.
AL = discord.AuditLogAction
LOGQ = None
LOG_TASK = None
BATCHES = {}
BOT_DELETED = deque(maxlen=500)   # messages the bot removed itself (AutoMod), already logged elsewhere
LOG_SEND_GAP = 1.2
GREEN = 0x3DDC84
DANGER_PERMS = ("administrator", "manage_guild", "manage_roles", "manage_channels", "ban_members", "kick_members",
                "moderate_members", "manage_messages", "manage_webhooks", "mention_everyone")
BOT_REASONS = ("Acknowledged the rules", "Joined Mushin", "New member: Traveler")  # already logged by the button itself
SKIP_ACTIONS = {AL.thread_create, AL.thread_update, AL.message_pin, AL.message_unpin, AL.automod_block_message,
                AL.automod_flag_message, AL.automod_timeout_member, AL.app_command_permission_update}
for _n in ("automod_quarantine_user", "home_settings_create", "home_settings_update"):
    if hasattr(AL, _n):
        SKIP_ACTIONS.add(getattr(AL, _n))
# actions the bot's own commands already log with the person who ran them
BOT_LOGGED = {AL.kick, AL.ban, AL.unban, AL.member_update, AL.message_delete, AL.message_bulk_delete,
              AL.overwrite_create, AL.overwrite_update, AL.overwrite_delete}


def qlog(e, file=None):
    """Queue a log embed for 審・void-century."""
    global LOGQ, LOG_TASK
    if LOGQ is None:
        LOGQ = asyncio.Queue()
    LOGQ.put_nowait((e, file))
    if LOG_TASK is None or LOG_TASK.done():
        LOG_TASK = asyncio.get_running_loop().create_task(_log_sender())


async def _log_sender():
    while True:
        e, file = await LOGQ.get()
        group, size = [e], len(e)
        while file is None and len(group) < 10 and not LOGQ.empty():
            nxt, nfile = LOGQ._queue[0]
            if nfile is not None or size + len(nxt) > 5800:
                break
            LOGQ.get_nowait()
            group.append(nxt)
            size += len(nxt)
        c = bot.get_channel(CH["logs"])
        if c is not None:
            try:
                if file is not None:
                    await c.send(embed=e, file=file, allowed_mentions=NO_PINGS)
                else:
                    await c.send(embeds=group, allowed_mentions=NO_PINGS)
            except discord.HTTPException as ex:
                print(f"logs: send failed ({ex})", flush=True)
            except Exception as ex:  # never let the sender die
                print(f"logs: {type(ex).__name__}: {ex}", flush=True)
        await asyncio.sleep(LOG_SEND_GAP)


def log_embed(title, desc=None, color=C.BLUE, fields=()):
    e = embed(title[:256], (desc or None) and desc[:4000], "Logs", color)
    for n, v in fields:
        e.add_field(name=n[:256], value=(v or "—")[:1024], inline=False)
    e.timestamp = dt.datetime.now(dt.timezone.utc)
    return e


def batch(key, title, line, color=C.BLUE, delay=8, header=""):
    """Gather lines under one key and post them as a single embed after `delay` seconds."""
    b = BATCHES.get(key)
    if b is None:
        b = BATCHES[key] = {"title": title, "color": color, "lines": [], "header": header}
        asyncio.get_running_loop().create_task(_flush_batch(key, delay))
    if line not in b["lines"]:
        b["lines"].append(line)


async def _flush_batch(key, delay):
    await asyncio.sleep(delay)
    b = BATCHES.pop(key, None)
    if not b or not b["lines"]:
        return
    text, shown = b["header"], 0
    for ln in b["lines"]:
        if len(text) + len(ln) + 40 > 3900:
            break
        text += ("\n" if text else "") + ln
        shown += 1
    if shown < len(b["lines"]):
        text += f"\n…and {len(b['lines']) - shown} more"
    qlog(log_embed(b["title"], text, b["color"]))


def who(entry):
    uid = getattr(entry, "user_id", None) or (entry.user.id if entry.user else None)
    if uid is None:
        return "Unknown"
    name = f" ({entry.user})" if entry.user else ""
    return f"<@{uid}>{name}"


def _mention(obj):
    if obj is None:
        return "none"
    if isinstance(obj, discord.Role):
        return obj.mention
    if isinstance(obj, (discord.abc.GuildChannel, discord.Thread)):
        return obj.mention
    if isinstance(obj, (discord.Member, discord.User)):
        return f"{obj.mention} ({obj})"
    if isinstance(obj, discord.Object):
        t = getattr(obj, "type", None)
        if t is discord.Role:
            return f"<@&{obj.id}>"
        if t in (discord.Member, discord.User):
            return f"<@{obj.id}>"
        return f"<#{obj.id}>"  # channels are the only other targets shown with _mention
    return str(obj)


def fmt_val(v):
    if v is None or v == "":
        return "none"
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, discord.Colour):
        return "default" if v.value == 0 else str(v)
    if isinstance(v, discord.Asset):
        return f"[image]({v.url})"
    if isinstance(v, dt.datetime):
        return f"<t:{int(v.timestamp())}:f>"
    if isinstance(v, discord.Permissions):
        on = [n for n, x in v if x]
        return ", ".join(perm_name(n) for n in on) or "none"
    if isinstance(v, tuple) and hasattr(v, "name") and hasattr(v, "value"):  # discord.py enum value
        return str(v.name).replace("_", " ")
    if isinstance(v, (list, tuple)):
        return ", ".join(fmt_val(x) for x in v) or "none"
    if isinstance(v, (discord.Role, discord.abc.GuildChannel, discord.Member, discord.User, discord.Object)):
        return _mention(v)
    s = str(v)
    return s if len(s) <= 300 else s[:297] + "…"


def perm_name(n):
    return n.replace("_", " ").replace("guild", "server").title()


def perm_diff(before, after):
    """'+Ban Members, −Kick Members' between two Permissions."""
    b = dict(before or discord.Permissions.none())
    a = dict(after or discord.Permissions.none())
    plus = [perm_name(n) for n, x in a.items() if x and not b.get(n)]
    minus = [perm_name(n) for n, x in b.items() if x and not a.get(n)]
    return ", ".join([f"+{p}" for p in plus] + [f"−{p}" for p in minus]) or "no change"


LABELS = {"name": "Name", "topic": "Topic", "slowmode_delay": "Slowmode (s)", "nsfw": "Age-restricted",
          "colour": "Color", "color": "Color", "secondary_colour": "Secondary color",
          "secondary_color": "Secondary color", "tertiary_colour": "Tertiary color", "tertiary_color": "Tertiary color", "hoist": "Shown separately", "mentionable": "Mentionable",
          "icon": "Icon", "banner": "Banner", "splash": "Invite splash", "verification_level": "Verification level",
          "explicit_content_filter": "Content filter", "default_notifications": "Default notifications",
          "afk_channel": "AFK channel", "afk_timeout": "AFK timeout", "system_channel": "System channel",
          "rules_channel": "Rules channel", "public_updates_channel": "Updates channel",
          "vanity_url_code": "Vanity URL", "mfa_level": "2FA for mods", "description": "Description",
          "bitrate": "Bitrate", "user_limit": "User limit", "rtc_region": "Voice region", "type": "Type",
          "default_auto_archive_duration": "Thread archive", "unicode_emoji": "Role emoji", "nick": "Nickname",
          "owner": "Owner", "premium_progress_bar_enabled": "Boost bar", "preferred_locale": "Language",
          "widget_enabled": "Widget", "parent_id": "Category", "position": "Position"}
QUIET_KEYS = {"id", "flags", "permission_overwrites", "overwrites", "available_tags", "default_reaction_emoji",
              "default_thread_slowmode_delay", "video_quality_mode", "system_channel_flags", "avatar", "tags",
              "permissions_new", "position", "parent_id"}  # position/category moves come from the channel event


def diff_lines(entry, skip=()):
    before, after = entry.changes.before, entry.changes.after
    keys = [k for k, _ in after] + [k for k, _ in before if not hasattr(after, k)]
    out, seen = [], set()
    for k in keys:
        label = LABELS.get(k, k.replace("_", " ").capitalize())
        if k in seen or label in seen or k in QUIET_KEYS or k in skip:
            continue
        seen.update((k, label))
        b, a = getattr(before, k, None), getattr(after, k, None)
        if k != "permissions" and fmt_val(b) == fmt_val(a):
            continue  # Discord sends unchanged fields (secondary/tertiary role colors) with some updates
        if k == "permissions":
            out.append(f"• **Permissions**: {perm_diff(b, a)}")
            continue
        if k == "parent_id":
            b, a = (f"<#{b}>" if b else None), (f"<#{a}>" if a else None)
        if k == "topic" or (isinstance(b, str) and isinstance(a, str) and len(b) + len(a) > 120):
            out.append(f"• **{label}**\n  Before: {fmt_val(b)}\n  After: {fmt_val(a)}")
        else:
            out.append(f"• **{label}**: {fmt_val(b)} → {fmt_val(a)}")
    return out


def ow_state(allow, deny, perm):
    if allow is not None and getattr(allow, perm, False):
        return "✅"
    if deny is not None and getattr(deny, perm, False):
        return "❌"
    return "➖"


def overwrite_line(entry):
    target = entry.extra
    b, a = entry.changes.before, entry.changes.after
    ba, bd, aa, ad = (getattr(b, "allow", None), getattr(b, "deny", None),
                      getattr(a, "allow", None), getattr(a, "deny", None))
    if entry.action is AL.overwrite_delete:
        return f"• {_mention(target)}: overwrite removed"
    perms = sorted({n for p in (ba, bd, aa, ad) if p is not None for n, x in p if x})
    parts = []
    for n in perms:
        s0, s1 = ow_state(ba, bd, n), ow_state(aa, ad, n)
        if s0 != s1:
            parts.append(f"{perm_name(n)} {s0}→{s1}" if entry.action is AL.overwrite_update else f"{perm_name(n)} {s1}")
    head = "overwrite added" if entry.action is AL.overwrite_create else "changed"
    return f"• {_mention(target)} {head}: " + (", ".join(parts) or "no permission changes")


def important_role(r):
    if not isinstance(r, discord.Role):
        return False
    if r.name in RANKS or r.name in STAFF_ROLES or is_rank(r.guild, r):
        return True
    return any(getattr(r.permissions, p, False) for p in DANGER_PERMS)


def picker_role_ids(guild):
    ids = set()
    for k in C.ROLE_CATS:
        ids.update(r.id for r in category_roles(guild, k))
    return ids


def _roles(lst, guild):
    out = []
    for r in lst or []:
        out.append(guild.get_role(r.id) or r if isinstance(r, discord.Object) else r)
    return out


def _rname(r):
    return r.mention if isinstance(r, discord.Role) else f"<@&{r.id}>"


PICKER_PENDING = {}  # member id -> {"add": [...], "rem": [...]}


def picker_change(member_id, added, removed):
    p = PICKER_PENDING.setdefault(member_id, {"add": [], "rem": []})
    for r in added:
        if r in p["rem"]:
            p["rem"].remove(r)
        elif r not in p["add"]:
            p["add"].append(r)
    for r in removed:
        if r in p["add"]:
            p["add"].remove(r)
        elif r not in p["rem"]:
            p["rem"].append(r)
    if "picker" not in BATCHES:
        BATCHES["picker"] = {"title": "Role picker • 選", "color": GREY, "lines": [], "header": ""}
        asyncio.get_running_loop().create_task(_flush_picker())


async def _flush_picker(delay=20):
    await asyncio.sleep(delay)
    b = BATCHES.setdefault("picker", {"title": "Role picker • 選", "color": GREY, "lines": [], "header": ""})
    for mid, p in list(PICKER_PENDING.items()):
        bits = [f"+{_rname(r)}" for r in p["add"]] + [f"−{_rname(r)}" for r in p["rem"]]
        if bits:
            b["lines"].append(f"• <@{mid}>: " + " ".join(bits))
    PICKER_PENDING.clear()
    await _flush_batch("picker", 0)


def log_member_roles(entry, guild):
    added = _roles(getattr(entry.changes.after, "roles", None), guild)
    removed = _roles(getattr(entry.changes.before, "roles", None), guild)
    if not added and not removed:
        return
    tid = entry.target.id if entry.target else None
    target = f"<@{tid}>" + (f" ({entry.target})" if isinstance(entry.target, (discord.Member, discord.User)) else "")
    by_bot = bot.user is not None and entry.user_id == bot.user.id
    reason = entry.reason or ""
    if by_bot and reason in BOT_REASONS:
        return
    imp_a = [r for r in added if important_role(r)]
    imp_r = [r for r in removed if important_role(r)]
    if imp_a or imp_r:
        fields = [("Member", target), ("By", who(entry))]
        if imp_a:
            fields.append(("Added", ", ".join(_rname(r) for r in imp_a)))
        if imp_r:
            fields.append(("Removed", ", ".join(_rname(r) for r in imp_r)))
        if reason:
            fields.append(("Reason", reason))
        qlog(log_embed("Important role change • 位", None, RED if imp_a else AMBER, fields))
    rest_a = [r for r in added if r not in imp_a]
    rest_r = [r for r in removed if r not in imp_r]
    if not rest_a and not rest_r:
        return
    if by_bot and reason == "Role picker":
        return picker_change(tid, rest_a, rest_r)
    bits = [f"+{_rname(r)}" for r in rest_a] + [f"−{_rname(r)}" for r in rest_r]
    line = f"• {target}: " + " ".join(bits) + f" • by {who(entry)}" + (f" • {reason}" if reason else "")
    batch(("roles", entry.user_id), "Roles updated", line, C.BLUE, delay=6)


def entry_channel_name(entry):
    t = entry.target
    name = getattr(entry.changes.after, "name", None) or getattr(entry.changes.before, "name", None)
    if isinstance(t, (discord.abc.GuildChannel, discord.Thread)):
        return t.mention, t.name
    return (f"<#{t.id}>" if t else "?"), (name or "unknown")


async def handle_audit(entry: discord.AuditLogEntry):
    g, a = entry.guild, entry.action
    by_bot = bot.user is not None and entry.user_id == bot.user.id
    if a in SKIP_ACTIONS or not isinstance(a, AL) or a.name.startswith("unknown"):
        return
    if a is AL.member_role_update:
        return log_member_roles(entry, g)
    if by_bot and a in BOT_LOGGED:
        return
    reason = [("Reason", entry.reason)] if entry.reason else []
    by = ("By", who(entry))

    # channels
    if a is AL.channel_create:
        mention, name = entry_channel_name(entry)
        t = getattr(entry.changes.after, "type", None)
        cat = getattr(entry.target, "category", None)
        return qlog(log_embed(f"Channel created • {name}", None, GREEN,
                              [("Channel", mention), ("Type", fmt_val(t)), ("Category", cat.name if cat else "none"),
                               by] + reason))
    if a is AL.channel_delete:
        _, name = entry_channel_name(entry)
        return qlog(log_embed(f"Channel deleted • {name}", None, RED,
                              [("Channel", f"#{name} (`{entry.target.id}`)"), by] + reason))
    if a is AL.channel_update:
        lines = diff_lines(entry)
        if by_bot and all(ln.startswith("• **Slowmode") for ln in lines):
            return  # /slowmode already logged it
        if not lines:
            return
        mention, name = entry_channel_name(entry)
        return qlog(log_embed(f"Channel updated • {name}", "\n".join(lines), AMBER,
                              [("Channel", mention), by] + reason))
    if a in (AL.overwrite_create, AL.overwrite_update, AL.overwrite_delete):
        mention, name = entry_channel_name(entry)
        return batch(("ow", entry.target.id if entry.target else 0, entry.user_id),
                     f"Channel permissions changed • {name}", overwrite_line(entry), AMBER, delay=8,
                     header=f"**Channel**: {mention}\n**By**: {who(entry)}\n")

    # roles
    if a is AL.role_create:
        r = entry.target
        name = getattr(entry.changes.after, "name", None) or getattr(r, "name", "new role")
        perms = getattr(entry.changes.after, "permissions", None)
        return qlog(log_embed(f"Role created • {name}", None, GREEN,
                              [("Role", _mention(r)), ("Permissions", fmt_val(perms) if perms else "none"), by]
                              + reason))
    if a is AL.role_delete:
        name = getattr(entry.changes.before, "name", None) or "unknown"
        perms = getattr(entry.changes.before, "permissions", None)
        return qlog(log_embed(f"Role deleted • {name}", None, RED,
                              [("Role", f"@{name} (`{entry.target.id}`)"),
                               ("Had permissions", fmt_val(perms) if perms else "none"), by] + reason))
    if a is AL.role_update:
        lines = diff_lines(entry)
        if not lines:
            return
        r = entry.target
        name = getattr(r, "name", None) or getattr(entry.changes.after, "name", None) or "role"
        return qlog(log_embed(f"Role updated • {name}", "\n".join(lines), AMBER, [("Role", _mention(r)), by] + reason))

    # members & moderation
    if a is AL.member_update:
        b, af = entry.changes.before, entry.changes.after
        tgt = _mention(entry.target)
        if hasattr(af, "nick") or hasattr(b, "nick"):
            batch("nicks", "Nickname changes",
                  f"• {tgt}: {fmt_val(getattr(b, 'nick', None))} → {fmt_val(getattr(af, 'nick', None))}"
                  + ("" if entry.target and entry.user_id == entry.target.id else f" • by {who(entry)}"),
                  GREY, delay=8)
        if hasattr(af, "timed_out_until") or hasattr(b, "timed_out_until"):
            until = getattr(af, "timed_out_until", None)
            if until:
                qlog(log_embed("Timeout", None, RED, [("Member", tgt), ("Until", fmt_val(until)), by] + reason))
            else:
                qlog(log_embed("Timeout removed", None, C.BLUE, [("Member", tgt), by] + reason))
        for k, word in (("mute", "server mute"), ("deaf", "server deafen")):
            if hasattr(af, k):
                batch("voice-mod", "Voice moderation",
                      f"• {tgt}: {word} {'on' if getattr(af, k) else 'off'} • by {who(entry)}", AMBER, delay=8)
        return
    if a is AL.kick:
        return qlog(log_embed("Kick", None, RED, [("Member", _mention(entry.target)), by] + reason))
    if a is AL.ban:
        return qlog(log_embed("Ban", None, RED, [("User", _mention(entry.target)), by] + reason))
    if a is AL.unban:
        return qlog(log_embed("Unban", None, C.BLUE, [("User", _mention(entry.target)), by] + reason))
    if a is AL.member_prune:
        ex = entry.extra
        return qlog(log_embed("Member prune", None, RED,
                              [("Removed", str(getattr(ex, "members_removed", "?"))),
                               ("Inactive for", f"{getattr(ex, 'delete_member_days', '?')} day(s)"), by] + reason))
    if a is AL.message_delete:
        ex = entry.extra
        return batch(("moddel", entry.user_id), "Messages deleted by a moderator",
                     f"• {getattr(ex, 'count', 1)} by {_mention(entry.target)} in "
                     f"{_mention(getattr(ex, 'channel', None))}", AMBER, delay=10, header=f"**By**: {who(entry)}\n")
    if a is AL.message_bulk_delete:
        ex = entry.extra
        return qlog(log_embed("Bulk delete", None, AMBER,
                              [("Channel", _mention(entry.target)), ("Messages", str(getattr(ex, "count", "?"))), by]))
    if a in (AL.member_move, AL.member_disconnect):
        ex = entry.extra
        what = "moved" if a is AL.member_move else "disconnected"
        where = f" to {_mention(getattr(ex, 'channel', None))}" if a is AL.member_move else ""
        return batch("voice-mod", "Voice moderation",
                     f"• {getattr(ex, 'count', 1)} member(s) {what}{where} • by {who(entry)}", AMBER, delay=8)

    # server
    if a is AL.guild_update:
        lines = diff_lines(entry)
        if lines:
            qlog(log_embed("Server settings changed", "\n".join(lines), AMBER, [by] + reason))
        return

    # emoji, stickers, webhooks, invites, integrations, AutoMod rules
    simple = {AL.emoji_create: ("Emoji added", GREEN), AL.emoji_delete: ("Emoji deleted", RED),
              AL.emoji_update: ("Emoji renamed", AMBER), AL.sticker_create: ("Sticker added", GREEN),
              AL.sticker_delete: ("Sticker deleted", RED), AL.sticker_update: ("Sticker updated", AMBER),
              AL.webhook_create: ("Webhook created", GREEN), AL.webhook_delete: ("Webhook deleted", RED),
              AL.webhook_update: ("Webhook updated", AMBER), AL.invite_create: ("Invite created", GREEN),
              AL.invite_delete: ("Invite deleted", RED), AL.invite_update: ("Invite updated", AMBER),
              AL.automod_rule_create: ("AutoMod rule created", GREEN),
              AL.automod_rule_delete: ("AutoMod rule deleted", RED),
              AL.automod_rule_update: ("AutoMod rule updated", AMBER),
              AL.bot_add: ("Bot added", RED), AL.integration_create: ("Integration added", AMBER),
              AL.integration_delete: ("Integration removed", AMBER)}
    if a in simple:
        title, color = simple[a]
        b, af = entry.changes.before, entry.changes.after
        name = getattr(af, "name", None) or getattr(b, "name", None) or getattr(af, "code", None) \
            or getattr(b, "code", None) or getattr(entry.target, "name", None) or ""
        if a in (AL.emoji_create, AL.emoji_delete, AL.emoji_update, AL.sticker_create, AL.sticker_delete,
                 AL.sticker_update):  # uploads come in bursts: one summary
            change = f"{fmt_val(getattr(b, 'name', None))} → {name}" if a in (AL.emoji_update, AL.sticker_update) \
                else name
            return batch(("emoji", entry.user_id), "Emoji & stickers", f"• {title}: {change}", color, delay=10,
                         header=f"**By**: {who(entry)}\n")
        fields = []
        if a in (AL.invite_create, AL.invite_delete):
            src = af if a is AL.invite_create else b
            fields.append(("Invite", f"discord.gg/{getattr(src, 'code', '?')} in "
                                     f"{_mention(getattr(src, 'channel', None))}"))
            mu, ma = getattr(src, "max_uses", None), getattr(src, "max_age", None)
            fields.append(("Limits", f"Uses: {mu or 'unlimited'} • Expires: "
                                     f"{fmt_delta(dt.timedelta(seconds=ma)) if ma else 'never'}"))
        elif a in (AL.webhook_create, AL.webhook_delete):
            src = af if a is AL.webhook_create else b
            fields.append(("Channel", _mention(getattr(src, "channel", None))))
        elif a in (AL.bot_add,):
            fields.append(("Bot", _mention(entry.target)))
        lines = diff_lines(entry) if a in (AL.emoji_update, AL.sticker_update, AL.webhook_update,
                                           AL.automod_rule_update, AL.invite_update) else []
        return qlog(log_embed(f"{title}" + (f" • {name}" if name else ""), "\n".join(lines) or None, color,
                              fields + [by] + reason))

    # anything else (scheduled events, stage, soundboard, onboarding…) as one quiet line
    batch("other", "Other server changes", f"• {a.name.replace('_', ' ')} • by {who(entry)}", GREY, delay=15)


@bot.event
async def on_audit_log_entry_create(entry: discord.AuditLogEntry):
    if entry.guild.id != GUILD_ID:
        return
    try:
        await handle_audit(entry)
    except Exception as ex:  # a log must never break the bot
        print(f"logs: audit {getattr(entry.action, 'name', '?')} failed: {type(ex).__name__}: {ex}", flush=True)


@bot.event
async def on_guild_channel_update(before, after):
    """Position and category moves (the audit log doesn't record reorders)."""
    if after.guild.id != GUILD_ID:
        return
    if before.category_id != after.category_id:
        batch("chanmove", "Channels moved",
              f"• {after.mention}: {before.category.name if before.category else 'no category'} → "
              f"{after.category.name if after.category else 'no category'}", AMBER, delay=8)
    elif before.position != after.position:
        batch("chanmove", "Channels moved", f"• {after.mention}: position {before.position} → {after.position}",
              AMBER, delay=8)


def _clip(text, n=1000):
    text = discord.utils.escape_markdown(text or "")
    return text if len(text) <= n else text[: n - 1] + "…"


@bot.event
async def on_raw_message_delete(p: discord.RawMessageDeleteEvent):
    if p.guild_id != GUILD_ID or p.channel_id == CH["logs"]:
        return
    if p.message_id in BOT_DELETED:
        return
    m = p.cached_message
    if m is None:
        return batch("del-uncached", "Messages deleted",
                     f"• <#{p.channel_id}> • message `{p.message_id}` • sent "
                     f"<t:{int(discord.utils.snowflake_time(p.message_id).timestamp())}:f> (content not cached)",
                     GREY, delay=10, header="Sent before my last restart, so I can't show the content.\n")
    if m.author.bot or m.webhook_id:
        return
    fields = [("Author", f"{m.author.mention} ({m.author})"), ("Channel", m.channel.mention),
              ("Sent", f"<t:{int(m.created_at.timestamp())}:f>")]
    if m.attachments:
        fields.append(("Attachments", "\n".join(a.filename for a in m.attachments)))
    if m.stickers:
        fields.append(("Stickers", ", ".join(s.name for s in m.stickers)))
    content = m.content if bot.intents.message_content else "(Message Content intent is off)"
    qlog(log_embed("Message deleted", _clip(content, 3500) or "*(no text)*", RED, fields))


@bot.event
async def on_raw_bulk_message_delete(p: discord.RawBulkMessageDeleteEvent):
    if p.guild_id != GUILD_ID or p.channel_id == CH["logs"]:
        return
    cached = sorted(p.cached_messages, key=lambda m: m.id)
    lines = [f"[{m.created_at:%Y-%m-%d %H:%M} UTC] {m.author} ({m.author.id}): {m.content}"
             + (f" [attachments: {', '.join(a.filename for a in m.attachments)}]" if m.attachments else "")
             for m in cached]
    e = log_embed("Bulk delete", None, AMBER, [("Channel", f"<#{p.channel_id}>"), ("Messages", str(len(p.message_ids))),
                                               ("With content saved", f"{len(cached)} (attached)" if cached else "0")])
    f = discord.File(io.BytesIO("\n".join(lines).encode()), filename="deleted.txt") if cached else None
    qlog(e, f)


@bot.event
async def on_raw_message_edit(p: discord.RawMessageUpdateEvent):
    if p.guild_id != GUILD_ID or p.channel_id == CH["logs"]:
        return
    data = p.data or {}
    if "content" not in data:
        return  # embed unfurl or pin, not an edit
    author = data.get("author") or {}
    if author.get("bot") or data.get("webhook_id"):
        return
    new = data.get("content") or ""
    old = p.cached_message.content if p.cached_message else None
    if old == new:
        return
    if not bot.intents.message_content:
        old, new = "(Message Content intent is off)", ""
    jump = f"https://discord.com/channels/{GUILD_ID}/{p.channel_id}/{p.message_id}"
    qlog(log_embed("Message edited", None, AMBER,
                   [("Author", f"<@{author.get('id')}> ({author.get('username', '?')})"),
                    ("Channel", f"<#{p.channel_id}> • [jump]({jump})"),
                    ("Before", _clip(old, 1000) if old is not None else "*(not cached)*"),
                    ("After", _clip(new, 1000) or "*(no text)*")]))


@bot.event
async def on_automod_action(ex: discord.AutoModAction):
    if ex.guild_id != GUILD_ID:
        return
    key = ("automod", ex.user_id, ex.channel_id, hash(ex.content))
    head = (f"**Member**: <@{ex.user_id}>\n**Channel**: {f'<#{ex.channel_id}>' if ex.channel_id else '—'}\n"
            f"**Trigger**: {fmt_val(ex.rule_trigger_type)}"
            + (f" (`{ex.matched_keyword}`)" if ex.matched_keyword else "")
            + f"\n**Content**: {_clip(ex.content, 900) or '—'}\n")
    batch(key, "AutoMod • Discord", f"• Action: {fmt_val(ex.action.type)}", RED, delay=3, header=head)


def account_age(user):
    days = (dt.datetime.now(dt.timezone.utc) - user.created_at).days
    return f"<t:{int(user.created_at.timestamp())}:D> ({days} day{'s' if days != 1 else ''} old)", days


async def startup_log():
    g = bot.get_guild(GUILD_ID)
    if g is None:
        return
    me = g.me
    notes = []
    if not me.guild_permissions.view_audit_log:
        notes.append("• **View Audit Log is missing**: who-did-what logs are off.")
    if not bot.intents.members:
        notes.append("• **Server Members intent is off**: join, leave and role-check features are limited.")
    if not bot.intents.message_content:
        notes.append("• **Message Content intent is off**: AutoMod checks and message content in logs are off.")
    for n in notes:
        print("logs: " + n.replace("*", ""), flush=True)
    on = [n for n, v in (("Members", bot.intents.members), ("Message Content", bot.intents.message_content),
                         ("Moderation", bot.intents.moderation), ("Guilds", bot.intents.guilds),
                         ("AutoMod", bot.intents.auto_moderation_execution)) if v]
    qlog(log_embed("Logging online", "\n".join(notes) or "Every log source is on.", GREY if not notes else AMBER,
                   [("Intents", ", ".join(on))]))


def privileged_intents_enabled(token):
    """(members, message_content) from the developer portal flags; None when it can't be checked."""
    try:
        r = urllib.request.urlopen(urllib.request.Request(
            "https://discord.com/api/v10/applications/@me",
            headers={"Authorization": f"Bot {token}", "User-Agent": "DiscordBot (mushin, 1.2)"}), timeout=15)
        f = json.loads(r.read()).get("flags", 0)
        return bool(f & (1 << 14 | 1 << 15)), bool(f & (1 << 18 | 1 << 19))
    except Exception as ex:
        print(f"intents: couldn't check the portal ({type(ex).__name__}); trying with them on", flush=True)
        return None


def restart_safe(reason):
    print(f"intents: {reason}. Restarting with Members and Message Content off; turn them on in the "
          f"Discord developer portal (Bot > Privileged Gateway Intents) for full features.", flush=True)
    os.environ["MUSHIN_SAFE_INTENTS"] = "1"
    os.execv(sys.executable, [sys.executable] + sys.argv)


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
        try:
            await startup_log()
        except Exception as ex:
            print(f"logs: startup check failed ({type(ex).__name__}: {ex})", flush=True)
    print(f"READY as {bot.user} ({bot.user.id})", flush=True)


if __name__ == "__main__":
    TOKEN = os.environ["DISCORD_TOKEN"]
    if not SAFE_INTENTS:
        flags = privileged_intents_enabled(TOKEN)
        if flags is not None and not all(flags):
            off = [n for n, v in zip(("Server Members", "Message Content"), flags) if not v]
            restart_safe(f"{' and '.join(off)} intent is off in the developer portal")
    try:
        bot.run(TOKEN)
    except discord.PrivilegedIntentsRequired:
        if SAFE_INTENTS:
            raise
        restart_safe("Discord refused the privileged intents")
