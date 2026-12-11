"""Transponder Snail — Mushin Guild bot (Rell Seas). v1.4

Rules panel buttons, the I Acknowledge and Join Mushin buttons, role pickers, the information desk,
welcome messages, ally/enemy panels, Rell update pings, auto-moderation, and slash commands:
/ally /kos /order, plus moderation (/purge /warn /unwarn /timeout /untimeout /kick /ban /unban
/slowmode /lock /unlock /sticky). Panels are posted once over the REST API and edited in place; every
button here is persistent, so they keep working across restarts. Warnings, AutoMod strikes, stickies and
lock records are kept in a pinned state message in 審・void-century, so they survive a wiped disk.
v1.2: /lock silences every role below Executive (only Executive and above can still talk) and /unlock restores
the exact earlier overwrites from a snapshot in the state message; full server logging to 審・void-century
(channels, roles, members, moderation done anywhere, messages, server settings, emoji/stickers/webhooks/invites,
AutoMod) built on the audit log, batched so it never spams.
v1.3: rank categories (The Sovereign / The Calamity / The Power) kept in step with ranks; contract board for allies
and enemies (one select menu per panel, one card per contract) fed by /contract and /bounty; /rank /role /support
/info /audit /mission (was /order) /event /giveaway; /wiki and /verify are registered but wait on the official wiki
and the Mushin Roblox group.
v1.4: /mission (no icon, 12h auto delete, 命・missions), /commands, /mastery, Buster Call (Trustee+, add only),
Guild Administrator label for Quorum+ (add only), contract cards with a Contract Agreement button, /warnings folded
into /audit, staff commands hidden from members (default permissions), DMs on moderation/consequence actions only.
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

import aiohttp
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
    "missions": 1579775316732149770,  # 命・missions (was 命・orders; renamed Dec 11, 2026)
    "rell_updates": 1571648350120443904,
    "logs": 1571649049138954260,  # 審・void-century
    "support": 1579775536908210186,  # 援・support-request (/support sos)
    "reps": 1580841249022148648,  # 使・representatives (/support asos)
    "events": 1571648368839491674,  # 祭・events (/event, /giveaway)
}
KEY_ROLE_ID = 1579752546153664572
KEY_ROLE = "Mushin Key"
RELL_PING_ROLE = "[🔔] Rell Updates"
ALLY_REP_ROLE = "Allied Representative"
RANKS = ["Associate", "Agent", "Enforcer", "Trustee", "Executive", "Quorum", "Vice-President", "President"]
STAFF_ROLES = {"President", "Vice President", "Vice-President", "Quorum", "Executive", "[+] Guild Administrator"}
HERE = os.path.dirname(os.path.abspath(__file__))
WELCOME_BANNER = "banner_welcome.png"
LIST_BANNERS = {"allies": ("banner_allies.png", "allies_v6.png"), "enemies": ("banner_enemies.png", "enemies_v6.png")}
STATE_FILE = os.path.join(HERE, "state.json")
STATE_TAG = "Transponder Snail state (do not delete)"
STICKY_TITLE = "Mushin's Notice • 貼"
STICKY_DELAY = 5
NO_PINGS = discord.AllowedMentions.none()
PRESENCE = "Waiting for Rell Seas to Release"
PANEL_TITLES = {C.WELCOME_TITLE, C.RULES_TITLE, C.ACK_TITLE, C.APPLY_TITLE, C.ROLES_TITLE, C.INFO_TITLE,
                C.ALLIES_TITLE, C.ENEMIES_TITLE, STICKY_TITLE, C.MISSIONS_TITLE}
RED, AMBER, GREY = 0xE5484D, 0xF5A524, 0x8A8F98
LOG_VERSION = "v1.4"  # log embeds; panels carry their own footer version
EXEC_ROLE_ID = 1567852160526323832
ALLY_REP_ROLE_ID = 1567852168231522378
PROTECTED_ROLE_IDS = {1580706071348121781, 1567859713876557824}  # PX-01, Transponder Snail
# rank ladder (role ids, name fallback) and the Authority category each rank belongs to
RANK_IDS = {"President": 1567848788377215037, "Vice President": 1579753639864438876, "Quorum": 1567849012940382268,
            "Executive": 1567852160526323832, "Trustee": 1567862129061793922, "Enforcer": 1567852151944908901,
            "Agent": 1567852157275996162, "Associate": 1567852154687979641}
CATEGORIES = {  # key: (role name, role id, ranks in it, Roblox group rank name)
    "sovereign": ("The Sovereign", 1580784580107968512, ("President", "Vice President", "Quorum"), "Sovereign"),
    "calamity": ("The Calamity", 1580797269832368128, ("Executive", "Trustee"), "Calamity"),
    "power": ("The Power", 1580797271778398228, ("Enforcer", "Agent", "Associate"), "Power"),
}
CATEGORY_IDS = {v[1] for v in CATEGORIES.values()}
MASTERY_DIVIDER = "極・Mastery"
CUSTOM_DIVIDER = "戯・Custom"
SPECIAL_DIVIDER = "特・Special"
STAFF_DIVIDER = "職・Staff"
HONORS_DIVIDER = "賞・Honors"
# Roblox: the Mushin group doesn't exist yet. Set ROBLOX_GROUP_ID (and a holder login) to switch on /verify and sync.
ROBLOX_GROUP_ID = None
ROBLOX_HOLDER = "themushinguild"
RANK_COOLDOWN = 86400   # v1.4: Executive rankers wait 1 day between /rank uses; Quorum+ have no cooldown
SUPPORT_COOLDOWN = 120  # seconds between /support calls, per caller
CENTRAL = "America/Chicago"
# v1.4
BUSTER_CALL_ROLE = "Buster Call"   # pinged by /support sos and asos; given automatically to Trustee+
BUSTER_CALL_ID = 1580862230432583761  # created Dec 11, 2026 in 特・Special under Sensei (red, no perms)
BUSTER_MIN_RANK = "Trustee"
GUILD_ADMIN_ROLE = "[+] Guild Administrator"   # a Roblox / in-game guild admin label; no Discord permissions
GUILD_ADMIN_ID = 1567852172715237496
GUILD_ADMIN_MIN_RANK = "Quorum"    # Quorum+ get it automatically; removed below Quorum, never from the owner or
                                   # President (Joshua, Dec 11, 2:34 AM)
SOVEREIGN_ID = 1580784580107968512  # The Sovereign: view + send in every channel through overrides (Dec 11)
SHIPWRIGHT_ID = 1580862237684535296  # occupation role created Dec 11, 2026
# faction roles (singular names since Dec 11, 2026); the picker reads them from under 派・Factions by position
FACTION_IDS = {"Pirate": 1567963193400098956, "Marine": 1567963192678944788, "Seas Government": 1579896133478514698,
               "Revolutionary": 1579896171684565003, "Civilian": 1580136344619847691}
MISSION_TTL = 12 * 3600            # missions delete themselves 12 hours after they're posted
LOCK_PERMS = ("send_messages", "send_messages_in_threads", "add_reactions")


# v1.4: hide staff commands from members (Joshua approved, Dec 11). Discord only hides by *permission*
# (default_member_permissions); a bot can't make a command visible to a role. So staff commands need a mod permission
# by default: Quorum, Vice President and President see them on their own (Quorum/VP have Kick/Ban/Timeout/Manage
# Messages since Dec 11). Trustee, Executive and Events Coordinator see theirs once a server admin adds role overrides
# in Server Settings > Integrations > Transponder Snail (one-time). The bot still checks ranks itself on every use.
HIDE_STAFF_COMMANDS = True
STAFF_GATES = {"trustee": discord.Permissions(moderate_members=True), "event": discord.Permissions(moderate_members=True),
               "exec": discord.Permissions(moderate_members=True), "quorum": discord.Permissions(ban_members=True)}


def staff_gate(level):
    """Sets default_member_permissions for a staff command (no-op when HIDE_STAFF_COMMANDS is off)."""
    def deco(cmd):
        if HIDE_STAFF_COMMANDS:
            perms = STAFF_GATES[level]
            if isinstance(cmd, (app_commands.Command, app_commands.Group)):
                cmd.default_permissions = perms
            else:
                cmd.__discord_app_commands_default_permissions__ = perms
        return cmd
    return deco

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
    return (r.position >= assoc.position and not r.managed and not r.name.startswith("━")
            and r.id not in CATEGORY_IDS and r.id not in PROTECTED_ROLE_IDS)


def rank_role(guild, name):
    rid = RANK_IDS.get(name)
    return (guild.get_role(rid) if rid else None) or role(guild, name) or role(guild, name.replace(" ", "-"))


def top_rank(member):
    """The member's highest rank role on the ladder, or None."""
    ranks = [r for r in getattr(member, "roles", []) if is_rank(member.guild, r)]
    return max(ranks, key=lambda r: r.position) if ranks else None


def category_role(guild, key):
    name, rid, _, _ = CATEGORIES[key]
    return guild.get_role(rid) or role(guild, name)


def category_for_rank(guild, rank):
    """Category key for a rank role: by name first, then by where it sits on the ladder."""
    if rank is None:
        return None
    for key, (_, _, ranks, _) in CATEGORIES.items():
        if rank.name in ranks or rank.name.replace("-", " ") in ranks or rank.id in {RANK_IDS.get(n) for n in ranks}:
            return key
    for key in ("sovereign", "calamity", "power"):  # renamed rank: place it by position against the ladder
        lowest = min((r for r in (rank_role(guild, n) for n in CATEGORIES[key][2]) if r), key=lambda r: r.position,
                     default=None)
        if lowest is not None and rank.position >= lowest.position:
            return key
    return None


def divider_section(guild, label):
    """Roles under the divider whose name contains label (stops at the next divider)."""
    ordered = sorted(guild.roles, key=lambda r: -r.position)
    out, inside = [], False
    for r in ordered:
        if r.name.startswith("━"):
            if inside:
                break
            inside = label in r.name
        elif inside and not r.managed and not r.is_default():
            out.append(r)
    return out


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


# v1.4: who gets a DM when a moderation or consequence action hits them. Only these actions DM; nothing else does.
# Approved by Joshua (Dec 11, 2026, 2:34 AM), bounty included. A closed DM fails silently.
DM_ON = {"warn", "auto_timeout", "automod", "timeout", "untimeout", "unwarn", "kick", "ban", "bounty"}
DM_TEXT = {  # action: (title, text). {fields} are filled per action.
    "warn": ("Mushin's Warning • 警", "You were warned in Mushin.\n\n• **Reason**: {reason}\n\n• **Warnings**: {n}"),
    "auto_timeout": ("Mushin's Timeout • 警", "You reached 3 warnings in Mushin and were timed out for 1 hour."),
    "automod": ("Mushin's AutoMod • 警", "AutoMod removed your message in {channel}.\n\n• **Reason**: {reason}\n\n"
                "• **Action**: {action}\n\n• **Strikes (24h)**: {n}"),
    "automod_kept": ("Mushin's AutoMod • 警", "AutoMod flagged your messages in {channel}.\n\n• **Reason**: {reason}"
                     "\n\n• **Action**: {action}\n\n• **Strikes (24h)**: {n}"),
    "timeout": ("Mushin's Timeout • 警", "You were timed out in Mushin for {duration}.\n\n• **Reason**: {reason}"),
    "untimeout": ("Mushin's Timeout • 警", "Your timeout in Mushin was removed. You can talk again."),
    "unwarn": ("Mushin's Warning • 警", "Your warnings and AutoMod strikes in Mushin were cleared."),
    "kick": ("Mushin's Kick • 警", "You were kicked from Mushin.\n\n• **Reason**: {reason}"),
    "ban": ("Mushin's Ban • 警", "You were banned from Mushin.\n\n• **Reason**: {reason}"),
    "bounty": ("Mushin's Bounty • 賞", "Mushin has placed a bounty on you.\n\n• **Reward**: {reward}"),
}


async def dm_consequence(user, which, /, **fields):
    """DM the target about a moderation/consequence action, if that action is on the DM list. Never raises."""
    if which not in DM_ON and not (which == "automod_kept" and "automod" in DM_ON):
        return None
    if user is None or getattr(user, "bot", False):
        return False
    title, text = DM_TEXT[which]
    return await dm_embed(user, embed(title, text.format(**fields), "Moderation", RED))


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
DEFAULT_STATE = {"warns": {}, "mwarns": {}, "stickies": {}, "locks": {},
                 # v1.3
                 "contracts": {},   # contract id -> contract (allies, enemies, misc, bounties)
                 "audit": [],       # staff actions done through the bot: {"u", "a", "t", "d", "ts"}
                 "giveaways": {},   # giveaway id -> {"ch", "msg", "prize", "w", "end", "host", "req", "e": [...]}
                 "roblox": {},      # member id -> {"name", "id"} once /verify is live
                 "meta": {},        # one-time migrations and counters
                 # v1.4
                 "missions": {},    # mission message id -> {"ch": channel id, "del": unix time to delete}
                 "cooldowns": {}}   # "rank" -> {member id: last /rank time} (survives restarts)
AUDIT_MAX = 1500


def _merge(s):
    out = {k: (type(v)(v) if isinstance(v, (dict, list)) else v) for k, v in DEFAULT_STATE.items()}
    if isinstance(s, dict):
        for k, v in DEFAULT_STATE.items():
            if isinstance(s.get(k), type(v)):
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


def audit(user_id, action, target_id=None, detail=""):
    """Record a staff action done through the bot, for /audit."""
    STATE["audit"].append({"u": int(user_id), "a": action, "t": int(target_id) if target_id else None,
                           "d": (detail or "")[:200], "ts": int(time.time())})
    if len(STATE["audit"]) > AUDIT_MAX:
        del STATE["audit"][: len(STATE["audit"]) - AUDIT_MAX]
    save_state()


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
        power = category_role(g, "power")
        try:
            if assoc:
                await m.add_roles(*[r for r in (assoc, power) if r], reason="Joined Mushin")
            if trav and trav in m.roles:
                await m.remove_roles(trav, reason="Joined Mushin")
        except discord.HTTPException:
            return await inter.followup.send("I couldn't update your roles. Please contact an Executive.",
                                             ephemeral=True)
        await roblox_accept_join(m)  # no-op until the Mushin Roblox group exists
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
        await inter.response.defer()  # the picker is private; its summary replaces it below (no DM since v1.4)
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
            return await self.reply(inter, embed(C.ROLES_TITLE, "I couldn't update your roles. Please contact an "
                                                 "Executive.", "Roles", RED))
        lines = [f"• Added {r.mention}" for r in add] + [f"• Removed {r.mention}" for r in remove]
        text = "\n".join(lines) if lines else "• No changes."
        await self.reply(inter, embed(C.ROLES_TITLE, text + "\n\nChange them anytime in 選・roles.", "Roles"))

    @staticmethod
    async def reply(inter, e):
        """Private summary in the roles channel: it replaces the picker (only the member sees it)."""
        try:
            await inter.edit_original_response(embed=e, view=None, allowed_mentions=NO_PINGS)
        except discord.HTTPException:
            try:
                await inter.followup.send(embed=e, ephemeral=True, allowed_mentions=NO_PINGS)
            except discord.HTTPException:
                pass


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


# ───────────────────────── allies 友 / enemies 敵: the contract board (v1.3) ─────────────────────────
# Each panel keeps its banner and intro, lists its contracts by name, and carries one select menu: picking a
# contract opens its full card privately. Contracts live in the state message; every change is also written to
# 審・void-century as before, and the old v1.2 entry buttons keep answering on any message that still has them.
LISTS = {
    "allies": (C.ALLIES_TITLE, C.ALLIES_LIST, discord.ButtonStyle.primary, "Allies"),
    "enemies": (C.ENEMIES_TITLE, C.ENEMIES_LIST, discord.ButtonStyle.danger, "Enemies"),
}
BOARD_VERSION = "v1.4"
MISC_COLOR = 0xB9A7FF
CONTRACT_TYPES = {  # type: (board, label, color, emoji)
    "ally": ("allies", "Alliance", C.BLUE, "🤝"),
    "misc": ("allies", "Agreement", MISC_COLOR, "📜"),
    "enemy": ("enemies", "Kill on Sight", RED, "⚔️"),
}
MISC_LIST = "Other Agreements"
BOARD_SHOWN = 10   # names listed in the panel text; the menu holds them all
BOARD_PAGE = 25    # options per select menu
BOARD_LOCKS = {"allies": asyncio.Lock(), "enemies": asyncio.Lock()}
# v1.4: details (who they are) and the contract (the signed text, like a rulebook) are separate, long-form fields
DETAILS_MAX = 1500
CONTRACT_MAX = 4000
EMBED_TOTAL = 5900   # stay under Discord's 6000 characters per message


class EntryButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:entry:(?P<kind>allies|enemies):(?P<log>\d+)"):
    """v1.2 entry buttons (kept so any old message still answers)."""
    def __init__(self, kind, log_id, label="Entry"):
        super().__init__(discord.ui.Button(label=label[:80], style=LISTS[kind][2],
                                           custom_id=f"mushin:entry:{kind}:{log_id}"))
        self.kind, self.log_id = kind, int(log_id)

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["kind"], match["log"], item.label or "Entry")

    async def callback(self, inter):
        c = next((x for x in STATE["contracts"].values() if x.get("log") == self.log_id), None)
        if c is not None:
            return await send_contract(inter, c)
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


def contract_board(c):
    return CONTRACT_TYPES.get(c.get("type"), ("allies",))[0]


def contract_label(c):
    if c.get("type") == "enemy" and c.get("reward"):
        return "Bounty"
    return CONTRACT_TYPES.get(c.get("type"), (None, "Contract"))[1]


def contract_emoji(c):
    if c.get("type") == "enemy" and c.get("reward"):
        return "💰"
    return CONTRACT_TYPES.get(c.get("type"), (None, None, None, "📜"))[3]


def board_contracts(kind):
    order = {"ally": 0, "misc": 1, "enemy": 0}
    items = [c for c in STATE["contracts"].values() if contract_board(c) == kind]
    return sorted(items, key=lambda c: (order.get(c.get("type"), 2), c.get("t", 0), c.get("name", "").lower()))


def find_contract(name, kind=None, types=None):
    key = (name or "").strip().lower()
    for c in STATE["contracts"].values():
        if c.get("name", "").strip().lower() != key:
            continue
        if kind and contract_board(c) != kind:
            continue
        if types and c.get("type") not in types:
            continue
        return c
    return None


def new_contract_id():
    n = int(STATE["meta"].get("next_contract", 1))
    while f"c{n}" in STATE["contracts"]:
        n += 1
    STATE["meta"]["next_contract"] = n + 1
    return f"c{n}"


def _bullet_list(items, fmt):
    lines = [f"• {fmt(c)}" for c in items[:BOARD_SHOWN]]
    if len(items) > BOARD_SHOWN:
        lines.append(f"• …and {len(items) - BOARD_SHOWN} more in the menu below")
    return "\n".join(lines) or "• N/A"


def board_description(kind, base, items):
    heading = LISTS[kind][1]
    if kind == "allies":
        allies = [c for c in items if c.get("type") == "ally"]
        misc = [c for c in items if c.get("type") == "misc"]
        text = base + f"\n\n**{heading}**\n" + _bullet_list(allies, lambda c: c["name"])
        if misc:
            text += f"\n\n**{MISC_LIST}**\n" + _bullet_list(misc, lambda c: c["name"])
    else:
        text = base + f"\n\n**{heading}**\n" + _bullet_list(
            items, lambda c: c["name"] + (" • 💰 Bounty" if c.get("reward") else ""))
    if items:
        text += "\n\n*Pick a contract from the menu below to read its terms.*"
    return text[:4096]


def board_select(kind, page, items):
    placeholder = "Read an alliance or agreement…" if kind == "allies" else "Read an enemy contract…"
    if page:
        placeholder = f"More contracts ({page * BOARD_PAGE + 1}–{page * BOARD_PAGE + len(items)})…"
    opts = []
    for c in items:
        detail = (c.get("details") or c.get("contract") or "").replace("\n", " ").strip()
        desc = contract_label(c) + (f" • {detail}" if detail else "")
        opts.append(discord.SelectOption(label=c["name"][:100], value=c["id"], description=desc[:100],
                                         emoji=contract_emoji(c)))
    return discord.ui.Select(custom_id=f"mushin:board:{kind}:{page}", placeholder=placeholder, min_values=1,
                             max_values=1, options=opts)


def board_pages(kind):
    items = board_contracts(kind)
    return [items[i:i + BOARD_PAGE] for i in range(0, len(items), BOARD_PAGE)]


def board_view(kind):
    view = discord.ui.View(timeout=None)
    pages = board_pages(kind)
    if not pages:
        return view
    view.add_item(BoardSelect(kind, 0, board_select(kind, 0, pages[0])))
    for p in range(1, min(len(pages), 6)):
        view.add_item(BoardPageButton(kind, p))
    return view


def contract_card(c):
    """The contract's main card: who they are (details) on top, then the facts. The contract text has its own embed."""
    kind = contract_board(c)
    color = RED if c.get("type") == "enemy" else CONTRACT_TYPES.get(c.get("type"), (0, 0, C.BLUE))[2]
    e = embed(c["name"][:256], (c.get("details") or "")[:DETAILS_MAX] or None, LISTS[kind][3], color,
              author=f"{LISTS[kind][0].split(' • ')[0]} • {contract_label(c)}")
    e.add_field(name="Contract", value=f"{contract_emoji(c)} {contract_label(c)} • Active\n"
                + ("Press **Contract Agreement** below to read it." if (c.get("contract") or "").strip()
                   else "No written contract yet."), inline=True)
    if c.get("t"):
        e.add_field(name="Since", value=f"<t:{int(c['t'])}:D>", inline=True)
    if c.get("by"):
        e.add_field(name="Signed by", value=f"<@{c['by']}>", inline=True)
    if c.get("reward"):
        e.add_field(name="Bounty", value=c["reward"][:1024], inline=False)
    if c.get("roblox"):
        e.add_field(name="Roblox", value=c["roblox"][:1024], inline=True)
    if c.get("discord_id"):
        e.add_field(name="Discord", value=f"<@{c['discord_id']}>", inline=True)
    for key, label in (("links", "Links"), ("reps", "Representatives")):
        if c.get(key):
            e.add_field(name=label, value=c[key][:1024], inline=False)
    if c.get("mt") and c.get("mt") != c.get("t"):
        e.add_field(name="Last modified", value=f"<t:{int(c['mt'])}:R>", inline=False)
    return e


def contract_text_embed(c):
    kind = contract_board(c)
    color = RED if c.get("type") == "enemy" else CONTRACT_TYPES.get(c.get("type"), (0, 0, C.BLUE))[2]
    return embed(f"📜 Contract • {c['name']}"[:256], c["contract"][:CONTRACT_MAX], LISTS[kind][3], color)


def contract_messages(c):
    """Lists of embeds to send, each list one message under Discord's 6000-character cap."""
    card = contract_card(c)
    if not c.get("contract"):
        return [[card]]
    text = contract_text_embed(c)
    if len(card) + len(text) <= EMBED_TOTAL:
        return [[card, text]]
    return [[card], [text]]


def card_view(c):
    """v1.4: the card carries a Contract Agreement button; the contract itself only opens when it's pressed."""
    view = discord.ui.View(timeout=None)
    has = bool((c.get("contract") or "").strip())
    btn = ContractAgreementButton(c["id"])
    btn.item.disabled = not has
    view.add_item(btn)
    return view


async def send_contract(inter, c):
    """Picking a contract on the board opens its card privately (details + facts) with a Contract Agreement button.
    The contract text is not shown until the viewer presses that button. Anyone who can see the board can open any."""
    await inter.response.send_message(embed=contract_card(c), view=card_view(c), ephemeral=True,
                                      allowed_mentions=NO_PINGS)


async def send_agreement(inter, c):
    """The guild's contract panel: the signed contract text, privately, split under Discord's limits."""
    if not (c.get("contract") or "").strip():
        return await inter.response.send_message(f"**{c['name']}** has no written contract yet.", ephemeral=True,
                                                 allowed_mentions=NO_PINGS)
    await inter.response.send_message(embed=contract_text_embed(c), ephemeral=True, allowed_mentions=NO_PINGS)


class ContractAgreementButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:cagree:(?P<cid>[\w-]+)"):
    def __init__(self, cid):
        super().__init__(discord.ui.Button(label="Contract Agreement", emoji="📜", style=discord.ButtonStyle.primary,
                                           custom_id=f"mushin:cagree:{cid}"))
        self.cid = cid

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["cid"])

    async def callback(self, inter):
        c = STATE["contracts"].get(self.cid)
        if c is None:
            return await inter.response.send_message("That contract has ended or was changed. Pick again from the "
                                                     "panel.", ephemeral=True)
        await send_agreement(inter, c)


class BoardSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"mushin:board:(?P<kind>allies|enemies):(?P<page>\d+)"):
    def __init__(self, kind, page, select=None):
        super().__init__(select or discord.ui.Select(custom_id=f"mushin:board:{kind}:{page}"))
        self.kind, self.page = kind, int(page)

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["kind"], match["page"], item)

    async def callback(self, inter):
        values = (inter.data or {}).get("values", [])
        c = STATE["contracts"].get(values[0]) if values else None
        if c is None:
            await inter.response.send_message("That contract has ended or was changed. Pick again from the panel.",
                                              ephemeral=True)
        else:
            await send_contract(inter, c)
        if inter.message is not None and not inter.message.flags.ephemeral:
            try:  # clear the picked option so the same contract can be opened again
                await inter.message.edit(view=board_view(self.kind))
            except discord.HTTPException:
                pass


class BoardPageButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:boardpg:(?P<kind>allies|enemies):(?P<page>\d+)"):
    def __init__(self, kind, page):
        start = int(page) * BOARD_PAGE + 1
        super().__init__(discord.ui.Button(label=f"Contracts {start}–{start + BOARD_PAGE - 1}",
                                           style=discord.ButtonStyle.secondary,
                                           custom_id=f"mushin:boardpg:{kind}:{page}"))
        self.kind, self.page = kind, int(page)

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["kind"], match["page"])

    async def callback(self, inter):
        pages = board_pages(self.kind)
        if self.page >= len(pages):
            return await inter.response.send_message("That page is empty now.", ephemeral=True)
        view = discord.ui.View(timeout=300)
        view.add_item(BoardSelect(self.kind, self.page, board_select(self.kind, self.page, pages[self.page])))
        await inter.response.send_message(view=view, ephemeral=True)


async def render_board(guild, kind):
    """Rebuild a panel from the contracts in state. Returns True when the panel was edited."""
    async with BOARD_LOCKS[kind]:
        title, heading, _, label = LISTS[kind]
        ch = chan(guild, kind)
        panel = await find_panel(ch, title) if ch else None
        if panel is None:
            print(f"board: couldn't find the {kind} panel", flush=True)
            return False
        e = panel.embeds[0]
        base = (e.description or "").split(f"\n\n**{heading}**\n")[0]
        e.description = board_description(kind, base, board_contracts(kind))
        e.set_footer(text=f"Mushin • {label} • {BOARD_VERSION}")
        view = board_view(kind)
        f, fname = banner_file(kind)
        try:
            if f is not None:
                e.set_image(url=f"attachment://{fname}")
                await panel.edit(embed=e, view=view, attachments=[f])
            else:
                await panel.edit(embed=e, view=view)  # leaves the current attachments untouched
        except discord.HTTPException as ex:
            print(f"board: couldn't edit the {kind} panel ({ex})", flush=True)
            return False
        return True


async def rep_members(guild, text):
    out = []
    for uid in {int(x) for x in re.findall(r"<@!?(\d+)>", text or "")}:
        m = await get_member(guild, uid)
        if m:
            out.append(m)
    return out


def rep_ids_elsewhere(exclude_id):
    """Members who represent any other active alliance (they keep Allied Representative)."""
    ids = set()
    for c in STATE["contracts"].values():
        if c.get("id") != exclude_id and c.get("type") == "ally":
            ids.update(int(x) for x in re.findall(r"<@!?(\d+)>", c.get("reps") or ""))
    return ids


async def sync_reps(guild, c, old_reps, new_reps):
    """Allied Representative follows the representatives named on alliance contracts."""
    rep = guild.get_role(ALLY_REP_ROLE_ID) or role(guild, ALLY_REP_ROLE)
    if rep is None or c.get("type") != "ally":
        return
    old_ids = {int(x) for x in re.findall(r"<@!?(\d+)>", old_reps or "")}
    new_ids = {int(x) for x in re.findall(r"<@!?(\d+)>", new_reps or "")}
    keep = rep_ids_elsewhere(c.get("id"))
    for uid in new_ids - old_ids:
        m = await get_member(guild, uid)
        if m and not m.bot and rep not in m.roles:
            try:
                await m.add_roles(rep, reason=f"Ally representative for {c['name']}")
            except discord.HTTPException:
                pass
    for uid in old_ids - new_ids - keep:
        m = await get_member(guild, uid)
        if m and rep in m.roles:
            try:
                await m.remove_roles(rep, reason=f"No longer representing {c['name']}")
            except discord.HTTPException:
                pass


def contract_fields(c):
    out = [("Type", contract_label(c))]
    for key, label in (("details", "Details"), ("contract", "Contract"), ("links", "Links"), ("reps", "Representatives"),
                       ("reward", "Bounty"), ("roblox", "Roblox")):
        if c.get(key):
            out.append((label, c[key]))
    if c.get("discord_id"):
        out.append(("Discord", f"<@{c['discord_id']}>"))
    return out


async def contract_name_autocomplete(inter: discord.Interaction, current: str):
    kind = getattr(inter.namespace, "type", None)
    cur = (current or "").lower()
    out = []
    for c in sorted(STATE["contracts"].values(), key=lambda c: c.get("name", "").lower()):
        if kind and c.get("type") != kind:
            continue
        if cur in c.get("name", "").lower():
            out.append(app_commands.Choice(name=f"{c['name']} ({contract_label(c)})"[:100], value=c["name"][:100]))
    return out[:25]


class ContractModal(discord.ui.Modal):
    """Long-form details and contract text for /contract create and modify (prefilled when modifying)."""
    def __init__(self, t, action, name, links="", reps="", existing=None):
        verb = "New" if action == "create" else "Edit"
        super().__init__(title=f"{verb} {CONTRACT_TYPES[t][1]} • {name}"[:45], timeout=900)
        self.t, self.action, self.name, self.links, self.reps = t, action, name, links, reps
        ex = existing or {}
        self.details = discord.ui.TextInput(
            style=discord.TextStyle.paragraph, required=False, max_length=DETAILS_MAX,
            default=(ex.get("details") or "")[:DETAILS_MAX] or None,
            placeholder="Who the organization or player is (description, invite link, etc.)")
        self.contract = discord.ui.TextInput(
            style=discord.TextStyle.paragraph, required=False, max_length=CONTRACT_MAX,
            default=(ex.get("contract") or "")[:CONTRACT_MAX] or None,
            placeholder="The signed contract: the rules both sides agreed to.")
        self.add_item(discord.ui.Label(text="Details", description="Who they are. Shown at the top of their card.",
                                       component=self.details))
        self.add_item(discord.ui.Label(text="Contract", description="The signed contract text. Everyone can read it "
                                       "on the board.", component=self.contract))

    async def on_submit(self, inter: discord.Interaction):
        await apply_contract(inter, self.t, self.action, self.name, self.details.value or "",
                             self.contract.value or "", self.links, self.reps)


@staff_gate("quorum")
@bot.tree.command(name="contract", description="Create, modify or end an alliance, enemy or other contract")
@app_commands.rename(ctype="type", organization="organization")
@app_commands.describe(ctype="Ally, enemy or another kind of agreement", action="Create, modify or terminate",
                       organization="Organization or player",
                       links="Links (server invite, group, proof); type none to clear",
                       representatives="Their representative(s); mention them. Type none to clear")
@app_commands.choices(ctype=[app_commands.Choice(name="ally", value="ally"),
                             app_commands.Choice(name="enemy", value="enemy"),
                             app_commands.Choice(name="misc", value="misc")],
                      action=[app_commands.Choice(name="create", value="create"),
                              app_commands.Choice(name="modify", value="modify"),
                              app_commands.Choice(name="terminate", value="terminate")])
@app_commands.autocomplete(organization=contract_name_autocomplete)
@rank_at_least("Quorum")
async def contract_cmd(inter: discord.Interaction, ctype: app_commands.Choice[str], action: app_commands.Choice[str],
                       organization: str, links: str = "", representatives: str = ""):
    """create/modify open a form for the long details and contract text; terminate acts right away."""
    g, t, name = inter.guild, ctype.value, organization.strip()[:100]
    kind = CONTRACT_TYPES[t][0]
    if not STATE_READY.is_set():
        return await inter.response.send_message("I'm still starting up. Try again in a few seconds.", ephemeral=True)
    existing = find_contract(name, kind=kind)
    if action.value == "create" and existing:
        return await inter.response.send_message(f"**{existing['name']}** already has a contract on "
                                                 f"{chan(g, kind).mention}. Use action **modify** to change it.",
                                                 ephemeral=True)
    if action.value in ("modify", "terminate") and (not existing or existing.get("type") != t):
        return await inter.response.send_message(f"There's no {t} contract named **{name}**.", ephemeral=True)
    if action.value == "terminate":
        await inter.response.defer(ephemeral=True)
        return await apply_contract(inter, t, "terminate", name)
    await inter.response.send_modal(ContractModal(t, action.value, existing["name"] if existing else name,
                                                  links, representatives, existing))


async def apply_contract(inter, t, action, name, details=None, terms=None, links="", representatives=""):
    """details/terms None = leave as is (modify). links/representatives: empty = leave, 'none' = clear."""
    if not inter.response.is_done():
        await inter.response.defer(ephemeral=True)
    await state_ready()
    g = inter.guild
    kind = CONTRACT_TYPES[t][0]
    existing = find_contract(name, kind=kind)
    now = int(time.time())
    clear = lambda v: v.strip().lower() in ("none", "-", "clear")
    if action == "create":
        if existing:
            return await inter.followup.send(f"**{existing['name']}** already has a contract on "
                                             f"{chan(g, kind).mention}. Use action **modify** to change it.",
                                             ephemeral=True)
        c = {"id": new_contract_id(), "type": t, "name": name, "details": (details or "")[:DETAILS_MAX],
             "contract": (terms or "")[:CONTRACT_MAX], "links": "" if clear(links) else links[:1000],
             "reps": "" if clear(representatives) else representatives[:1000], "by": inter.user.id, "t": now,
             "mt": now}
        src = await log(g, f"Contract created • {name}", f"By {inter.user.mention}", CONTRACT_TYPES[t][2],
                        contract_fields(c))
        c["log"] = src.id if src else None
        STATE["contracts"][c["id"]] = c
        save_state()
        await sync_reps(g, c, "", c["reps"])
        word = "created"
    elif action == "modify":
        if not existing or existing.get("type") != t:
            return await inter.followup.send(f"There's no {t} contract named **{name}**.", ephemeral=True)
        c, old_reps = existing, existing.get("reps", "")
        changes = []
        for key, val, cap in (("details", details, DETAILS_MAX), ("contract", terms, CONTRACT_MAX)):
            if val is not None and val[:cap] != c.get(key, ""):
                c[key] = val[:cap]  # the form is prefilled, so an emptied box means clear it
                changes.append(key)
        for key, val in (("links", links), ("reps", representatives)):
            if val:
                new = "" if clear(val) else val[:1000]
                if new != c.get(key, ""):
                    c[key] = new
                    changes.append(key)
        if not changes:
            return await inter.followup.send("Nothing changed.", ephemeral=True)
        c["mt"] = now
        save_state()
        await sync_reps(g, c, old_reps, c.get("reps", ""))
        await log(g, f"Contract modified • {c['name']}", f"By {inter.user.mention}\nChanged: "
                  + ", ".join({"reps": "representatives"}.get(k, k) for k in changes),
                  AMBER, contract_fields(c))
        word = "modified"
    else:
        if not existing or existing.get("type") != t:
            return await inter.followup.send(f"There's no {t} contract named **{name}**.", ephemeral=True)
        c = STATE["contracts"].pop(existing["id"])
        save_state()
        await sync_reps(g, c, c.get("reps", ""), "")
        await delete_poster(g, c)
        await log(g, f"Contract terminated • {c['name']}", f"By {inter.user.mention}", GREY, contract_fields(c))
        word = "terminated"
    audit(inter.user.id, f"contract {word}", None, f"{t}: {c['name']}")
    ok = await render_board(g, kind)
    await inter.followup.send(f"Contract {word}: **{c['name']}** ({contract_label(c)})."
                              + (f" {chan(g, kind).mention} is updated." if ok else
                                 " The panel couldn't be updated; ask a Quorum member to check it."),
                              ephemeral=True, allowed_mentions=NO_PINGS)


# ───────────────────────── bounties 懸 ─────────────────────────
BOUNTY_TITLE = "Mushin's Bounty • 懸"


async def roblox_lookup(username):
    """Public Roblox lookup: {"id", "name", "display", "avatar"} or None."""
    try:
        timeout = aiohttp.ClientTimeout(total=8)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.post("https://users.roblox.com/v1/usernames/users",
                              json={"usernames": [username], "excludeBannedUsers": False}) as r:
                data = await r.json()
            d = (data.get("data") or [None])[0]
            if not d:
                return None
            info = {"id": d["id"], "name": d["name"], "display": d.get("displayName"), "avatar": None}
            try:
                async with s.get("https://thumbnails.roblox.com/v1/users/avatar-headshot",
                                 params={"userIds": str(d["id"]), "size": "150x150", "format": "Png"}) as r:
                    t = await r.json()
                info["avatar"] = (t.get("data") or [{}])[0].get("imageUrl")
            except Exception:
                pass
            return info
    except Exception as ex:
        print(f"roblox: lookup failed for {username} ({type(ex).__name__})", flush=True)
        return None


def bounty_embed(c, rb=None):
    e = embed(BOUNTY_TITLE, f"A bounty has been placed on **{c['name']}**. Bring proof of the kill to a member of "
              "the Quorum to claim it.", "Bounties", RED)
    e.add_field(name="Roblox", value=(f"[{rb['name']}](https://www.roblox.com/users/{rb['id']}/profile)"
                                      if rb else c.get("roblox") or c["name"]), inline=True)
    if c.get("discord_id"):
        e.add_field(name="Discord", value=f"<@{c['discord_id']}>", inline=True)
    e.add_field(name="Reward", value=c.get("reward") or "—", inline=False)
    if c.get("details"):
        e.add_field(name="Details", value=c["details"][:1024], inline=False)
    e.add_field(name="Placed by", value=f"<@{c['by']}>", inline=True)
    if rb and rb.get("avatar"):
        e.set_thumbnail(url=rb["avatar"])
    return e


async def delete_poster(guild, c):
    if not c.get("poster"):
        return
    ch = chan(guild, "enemies")
    try:
        await ch.get_partial_message(int(c["poster"])).delete()
    except (discord.HTTPException, AttributeError):
        pass


@staff_gate("trustee")
@bot.tree.command(name="bounty", description="Put a bounty on a player (adds them to the enemies list)")
@app_commands.describe(roblox_username="Their Roblox username", reward="The reward (anything)",
                       discord_user="Their Discord account, if they're in this server",
                       details="Why (optional)")
@rank_at_least("Trustee")
async def bounty(inter: discord.Interaction, roblox_username: str, reward: str, discord_user: discord.User = None,
                 details: str = ""):
    await inter.response.defer(ephemeral=True)
    await state_ready()
    g, name = inter.guild, roblox_username.strip()[:60]
    rb = await roblox_lookup(name)
    if rb:
        name = rb["name"]
    now = int(time.time())
    c = find_contract(name, kind="enemies")
    created = c is None
    if created:
        c = {"id": new_contract_id(), "type": "enemy", "name": name, "details": details[:1000], "contract": "",
             "links": "", "reps": "", "by": inter.user.id, "t": now}
        STATE["contracts"][c["id"]] = c
    elif details:
        c["details"] = details[:1000]
    c.update({"reward": reward[:500], "roblox": name, "individual": True, "mt": now, "by": c.get("by") or inter.user.id})
    if discord_user is not None:
        c["discord_id"] = discord_user.id
    save_state()
    ch = chan(g, "enemies")
    await delete_poster(g, c)  # one poster per target: a new reward replaces the old poster
    try:
        msg = await ch.send(embed=bounty_embed(c, rb), allowed_mentions=NO_PINGS)
        c["poster"] = msg.id
        save_state()
    except discord.HTTPException as ex:
        print(f"bounty: couldn't post ({ex})", flush=True)
    src = await log(g, f"Bounty {'placed' if created else 'updated'} • {name}", f"By {inter.user.mention}", RED,
                    contract_fields(c))
    if created and src:
        c["log"] = src.id
        save_state()
    audit(inter.user.id, "bounty", discord_user.id if discord_user else None, f"{name}: {reward}")
    dm_note = ""
    if discord_user is not None:  # DM only if they're in this server (Joshua, Dec 11); otherwise skip silently
        target = await get_member(g, discord_user.id)
        if target is not None and await dm_consequence(target, "bounty", reward=reward[:500]) is False:
            dm_note = " Their DMs are closed."
    await render_board(g, "enemies")
    await inter.followup.send(f"Bounty {'placed on' if created else 'updated for'} **{name}** in {ch.mention}."
                              + ("" if rb else " (I couldn't find that name on Roblox, so check the spelling.)")
                              + dm_note, ephemeral=True, allowed_mentions=NO_PINGS)


async def migrate_boards(guild):
    """One time: turn the v1.2 entry buttons (and their void-century logs) into contracts, then redraw both panels."""
    if STATE["meta"].get("contracts_v") == 1:
        return
    logs = chan(guild, "logs")
    for kind, ctype in (("allies", "ally"), ("enemies", "enemy")):
        ch = chan(guild, kind)
        panel = await find_panel(ch, LISTS[kind][0]) if ch else None
        if panel is None:
            print(f"migrate: {kind} panel not found; will try again on the next start", flush=True)
            return
        for row in panel.components:
            for comp in getattr(row, "children", []):
                m = re.fullmatch(r"mushin:entry:\w+:(\d+)", getattr(comp, "custom_id", None) or "")
                if not m or find_contract(comp.label, kind=kind):
                    continue
                log_id = int(m[1])
                c = {"id": new_contract_id(), "type": ctype, "name": (comp.label or "Entry")[:100], "details": "",
                     "contract": "", "links": "", "reps": "", "log": log_id,
                     "t": int(discord.utils.snowflake_time(log_id).timestamp())}
                try:
                    src = await logs.fetch_message(log_id)
                    data = src.embeds[0]
                    for f in data.fields:
                        v = "" if f.value in ("—", "-") else f.value
                        key = {"Details": "details", "Representatives": "reps", "Bounty": "reward"}.get(f.name)
                        if key:
                            c[key] = v[:1000]
                    by = re.search(r"<@!?(\d+)>", data.description or "")
                    if by:
                        c["by"] = int(by[1])
                except (discord.HTTPException, IndexError, AttributeError) as ex:
                    print(f"migrate: log {log_id} unreadable ({ex}); kept the name only", flush=True)
                c["mt"] = c["t"]
                STATE["contracts"][c["id"]] = c
    STATE["meta"]["contracts_v"] = 1
    save_state()
    for kind in ("allies", "enemies"):
        await render_board(guild, kind)
    print(f"migrate: {len(STATE['contracts'])} contract(s) on the board", flush=True)
    qlog(log_embed("Contract board ready", f"Moved {len(STATE['contracts'])} existing entr"
                   f"{'y' if len(STATE['contracts']) == 1 else 'ies'} to the v1.3 contract board. "
                   "The original log messages are untouched.", GREY))


# ───────────────────────── missions 命 (was /order) ─────────────────────────
ORDER_TITLE = "Mushin's Order • 命"
MISSION_TITLE = "Mushin's Mission • 命"
MISSION_BOARD_TITLE = C.MISSIONS_TITLE  # the info panel in the missions channel (never auto-deleted)


class MissionView(discord.ui.View):
    """Acknowledge button on mission posts. custom_id stays mushin:order_ack so posts from v1.3 keep working."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Acknowledge", style=discord.ButtonStyle.primary, custom_id="mushin:order_ack")
    async def ack(self, inter, button):
        e = inter.message.embeds[0]
        field = next((f for f in e.fields if f.name.startswith("Acknowledged")), None)
        current = [] if (field is None or field.value == "—") else field.value.split(", ")
        if inter.user.mention in current:
            return await inter.response.send_message("You already acknowledged this.", ephemeral=True)
        current.append(inter.user.mention)
        e.clear_fields()
        e.add_field(name=f"Acknowledged ({len(current)})", value=", ".join(current)[:1024], inline=False)
        await inter.response.edit_message(embed=e)


def mission_embed(user, text):
    e = embed(MISSION_TITLE, f"{user.mention} has assigned Mushin a mission!\n\n**{text}**", "Missions")
    e.add_field(name="Acknowledged (0)", value="—", inline=False)
    return e


def schedule_mission_delete(msg_id, channel_id, posted_at):
    STATE["missions"][str(msg_id)] = {"ch": int(channel_id), "del": int(posted_at + MISSION_TTL)}
    save_state()


async def expire_missions(now=None):
    """Delete missions whose 12 hours are up. Runs every 15s; the schedule lives in state, so restarts keep it."""
    now = now or time.time()
    guild = bot.get_guild(GUILD_ID)
    done = []
    for mid, m in list(STATE["missions"].items()):
        if m.get("del", 0) > now:
            continue
        ch = guild.get_channel(m["ch"]) if guild else None
        if ch is not None:
            try:
                await ch.get_partial_message(int(mid)).delete()
            except discord.NotFound:
                pass
            except discord.HTTPException as ex:
                print(f"mission: couldn't delete {mid} ({ex})", flush=True)
                continue
        done.append(mid)
    for mid in done:
        STATE["missions"].pop(mid, None)
    if done:
        save_state()
    return done


async def adopt_missions(guild):
    """Startup: missions posted before v1.4 (or missed while offline) get their 12-hour timer from when they
    were posted. Only the bot's mission posts; the Mission Board panel and people's messages are never touched."""
    ch = chan(guild, "missions")
    if ch is None:
        return 0
    n = 0
    async for msg in ch.history(limit=100):
        if (msg.author.id == bot.user.id and msg.embeds and msg.embeds[0].title in (MISSION_TITLE, ORDER_TITLE)
                and str(msg.id) not in STATE["missions"]):
            schedule_mission_delete(msg.id, ch.id, msg.created_at.timestamp())
            n += 1
    return n


@staff_gate("trustee")
@bot.tree.command(name="mission", description="Assign a mission for Mushin to complete")
@app_commands.describe(mission="What Mushin needs to do (what, where, when)")
@rank_at_least("Trustee")
async def mission(inter: discord.Interaction, mission: str):
    c = chan(inter.guild, "missions")
    msg = await c.send(content="@here", embed=mission_embed(inter.user, mission), view=MissionView(),
                       allowed_mentions=discord.AllowedMentions(everyone=True, users=False, roles=False))
    schedule_mission_delete(msg.id, c.id, time.time())
    await inter.response.send_message(f"Mission posted in {c.mention}. It deletes itself in 12 hours.",
                                      ephemeral=True)
    audit(inter.user.id, "mission", None, mission)
    await log(inter.guild, "Mission assigned", f"{inter.user.mention}: {mission}")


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


@staff_gate("exec")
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
    audit(inter.user.id, "purge", user.id if user else None, f"{len(deleted)} in #{ch.name}")
    await log(inter.guild, "Purge", f"**By**: {inter.user.mention}\n**Channel**: {ch.mention}\n"
              f"**Deleted**: {len(deleted)}" + (f"\n**From**: {user.mention}" if user else ""), AMBER)


@staff_gate("exec")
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
    audit(inter.user.id, "warn", member.id, reason)
    dmed = await dm_consequence(member, "warn", reason=reason, n=n)
    extra = ""
    if n == 3:
        if hierarchy_error(inter, member) is None:
            try:
                await member.timeout(dt.timedelta(hours=1), reason="3 warnings")
                extra = " They reached 3 warnings and were timed out for 1 hour."
                await dm_consequence(member, "auto_timeout")
                await log(inter.guild, "Auto timeout • 3 warnings", f"{member.mention} timed out for 1h.", RED)
            except discord.HTTPException:
                extra = " They reached 3 warnings, but the automatic timeout failed."
        else:
            extra = " They reached 3 warnings, but I can't time them out (role order)."
    await inter.followup.send(f"Warned {member.mention} ({n} warning{'s' if n != 1 else ''})."
                              f"{' Their DMs are closed.' if dmed is False else ''}{extra}", ephemeral=True,
                              allowed_mentions=NO_PINGS)
    await log(inter.guild, "Warning", f"**Member**: {member.mention} ({member})\n**By**: {inter.user.mention}\n"
              f"**Reason**: {reason}\n**Warnings**: {n}", AMBER)
    if n >= 5:
        q = role(inter.guild, "Quorum")
        await log(inter.guild, f"{n} warnings • decision needed",
                  f"{member.mention} ({member}) now has {n} warnings. Quorum, please decide on a kick or ban.",
                  RED, ping=q)


@staff_gate("exec")
@bot.tree.command(name="unwarn", description="Clear a member's warnings and AutoMod strikes")
@app_commands.describe(member="Whose warnings to clear")
@rank_at_least("Executive")
async def unwarn(inter: discord.Interaction, member: discord.Member):
    await state_ready()
    n = len(STATE["mwarns"].pop(str(member.id), []))
    s = len(STATE["warns"].pop(str(member.id), []))
    save_state()
    audit(inter.user.id, "unwarn", member.id, f"{n} warning(s), {s} strike(s)")
    if n or s:
        await dm_consequence(member, "unwarn")
    await inter.response.send_message(f"Cleared {n} warning(s) and {s} AutoMod strike(s) for {member.mention}.",
                                      ephemeral=True, allowed_mentions=NO_PINGS)
    await log(inter.guild, "Warnings cleared", f"**Member**: {member.mention}\n**By**: {inter.user.mention}\n"
              f"**Cleared**: {n} warning(s), {s} AutoMod strike(s)")


@staff_gate("exec")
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
    audit(inter.user.id, "timeout", member.id, f"{fmt_delta(d)}: {reason}")
    await dm_consequence(member, "timeout", duration=fmt_delta(d), reason=reason)
    await log(inter.guild, "Timeout", f"**Member**: {member.mention} ({member})\n**By**: {inter.user.mention}\n"
              f"**Duration**: {fmt_delta(d)}\n**Reason**: {reason}", RED)


@staff_gate("exec")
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
    audit(inter.user.id, "untimeout", member.id)
    await dm_consequence(member, "untimeout")
    await log(inter.guild, "Timeout removed", f"**Member**: {member.mention}\n**By**: {inter.user.mention}")


@staff_gate("exec")
@bot.tree.command(name="kick", description="Kick a member")
@app_commands.describe(member="Who", reason="Why")
@rank_at_least("Executive")
async def kick(inter: discord.Interaction, member: discord.Member, reason: str):
    err = hierarchy_error(inter, member)
    if err:
        return await inter.response.send_message(err, ephemeral=True, allowed_mentions=NO_PINGS)
    await inter.response.defer(ephemeral=True)
    await dm_consequence(member, "kick", reason=reason)  # before the kick: after it we share no server
    try:
        await member.kick(reason=f"{inter.user}: {reason}")
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Kick failed: {ex.text or ex}", ephemeral=True)
    await inter.followup.send(f"Kicked {member}.", ephemeral=True)
    audit(inter.user.id, "kick", member.id, reason)
    await log(inter.guild, "Kick", f"**Member**: {member} ({member.id})\n**By**: {inter.user.mention}\n"
              f"**Reason**: {reason}", RED)


@staff_gate("quorum")
@bot.tree.command(name="ban", description="Ban a member (Quorum)")
@app_commands.describe(member="Who", reason="Why", delete_days="Delete their messages from the last 0-7 days")
@rank_at_least("Quorum")
async def ban(inter: discord.Interaction, member: discord.Member, reason: str,
              delete_days: app_commands.Range[int, 0, 7] = 0):
    err = hierarchy_error(inter, member)
    if err:
        return await inter.response.send_message(err, ephemeral=True, allowed_mentions=NO_PINGS)
    await inter.response.defer(ephemeral=True)
    await dm_consequence(member, "ban", reason=reason)  # before the ban: after it we share no server
    try:
        await inter.guild.ban(member, reason=f"{inter.user}: {reason}", delete_message_seconds=delete_days * 86400)
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Ban failed: {ex.text or ex}", ephemeral=True)
    await inter.followup.send(f"Banned {member}.", ephemeral=True)
    audit(inter.user.id, "ban", member.id, reason)
    await log(inter.guild, "Ban", f"**Member**: {member} ({member.id})\n**By**: {inter.user.mention}\n"
              f"**Reason**: {reason}\n**Messages deleted**: last {delete_days} day(s)", RED)


@staff_gate("quorum")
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
    audit(inter.user.id, "unban", uid)
    await log(inter.guild, "Unban", f"**User**: {entry.user} ({uid})\n**By**: {inter.user.mention}")


@staff_gate("exec")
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
    audit(inter.user.id, "slowmode", None, f"#{ch.name}: {seconds}s")
    await log(inter.guild, "Slowmode", f"**Channel**: {ch.mention}\n**By**: {inter.user.mention}\n"
              f"**Delay**: {seconds}s")


def exec_role(guild):
    return role(guild, "Executive") or guild.get_role(EXEC_ROLE_ID)


def speaks_when_locked(guild, target, exe):
    """Executive and above (and anyone with Administrator) keep talking in a locked channel. The Sovereign category
    role is left alone too: it is how President, Vice President and Quorum see and type everywhere (v1.4)."""
    if isinstance(target, discord.Role):
        return (target.permissions.administrator or target.id == SOVEREIGN_ID
                or (exe is not None and target >= exe))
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
    audit(inter.user.id, "lock" if lock else "unlock", None, f"#{ch.name}")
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


@staff_gate("exec")
@bot.tree.command(name="lock", description="Only Executive and above can talk in a channel")
@app_commands.describe(channel="Defaults to this channel")
@rank_at_least("Executive")
async def lock(inter: discord.Interaction, channel: discord.TextChannel = None):
    await set_lock(inter, channel, True)


@staff_gate("exec")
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
sticky = staff_gate("exec")(sticky)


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
    audit(inter.user.id, "sticky set", None, f"#{ch.name}")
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
    audit(inter.user.id, "sticky remove", None, f"#{ch.name}")
    await log(inter.guild, "Sticky removed", f"**Channel**: {ch.mention}\n**By**: {inter.user.mention}")


bot.tree.add_command(sticky)


# ───────────────────────── v1.3: ranks 位 & Authority categories 権 ─────────────────────────
RANK_LAST = {}       # ranker id -> last /rank time
SUPPORT_LAST = {}    # caller id -> last /support time
CAT_TASKS = {}       # member id -> pending category sync
CAT_REASON = "Rank category"


async def roblox_set_category(member, cat_key):
    """Move the member to their category's rank in the Mushin Roblox group. Off until the group exists."""
    if not ROBLOX_GROUP_ID:
        return None
    link = STATE["roblox"].get(str(member.id))
    if not link:
        return "Their Roblox account isn't linked yet, so the group rank wasn't changed."
    # The group holder's login isn't configured on the host yet; ranking stays manual until it is.
    return "Roblox group sync isn't configured on the host yet."


async def roblox_accept_join(member):
    """Accept the member's pending join request in the Mushin Roblox group. Off until the group exists."""
    if not ROBLOX_GROUP_ID:
        return None
    return None


def buster_role(guild):
    return (guild.get_role(BUSTER_CALL_ID) if BUSTER_CALL_ID else None) or role(guild, BUSTER_CALL_ROLE)


def is_trustee_plus(member):
    """Trustee or higher on the rank ladder (by position, so renamed ranks still count)."""
    tr = rank_role(member.guild, BUSTER_MIN_RANK)
    rank = top_rank(member)
    return tr is not None and rank is not None and rank.position >= tr.position


async def sync_buster(member):
    """Trustee+ get Buster Call. Add only: Joshua's rule (Dec 11) is that it's never removed automatically."""
    bc = buster_role(member.guild)
    if bc is None or member.bot:
        return False
    try:
        if is_trustee_plus(member) and bc not in member.roles:
            await member.add_roles(bc, reason="Buster Call: Trustee+")
            return True
    except discord.HTTPException as ex:
        print(f"buster call: couldn't update {member.id} ({ex})", flush=True)
    return False


def guild_admin_role(guild):
    return guild.get_role(GUILD_ADMIN_ID) or role(guild, GUILD_ADMIN_ROLE)


def is_quorum_plus(member):
    q = rank_role(member.guild, GUILD_ADMIN_MIN_RANK)
    rank = top_rank(member)
    return q is not None and rank is not None and rank.position >= q.position


def keeps_guild_admin(member):
    """The server owner and the President always keep Guild Administrator."""
    if member.id == getattr(member.guild, "owner_id", None):
        return True
    pres = rank_role(member.guild, "President")
    return pres is not None and pres in member.roles


async def sync_guild_admin(member):
    """Quorum+ get [+] Guild Administrator (a Roblox/in-game label with no Discord perms); anyone below Quorum loses
    it (Joshua, Dec 11, 2:34 AM). Never taken from the server owner or the President. Runs on rank changes and on
    startup. Returns "added", "removed" or False."""
    ga = guild_admin_role(member.guild)
    if ga is None or member.bot:
        return False
    if rank_role(member.guild, GUILD_ADMIN_MIN_RANK) is None:  # safety: can't tell who is Quorum+, so change nothing
        print("guild admin: Quorum role not found; not changing anyone", flush=True)
        return False
    quorum_plus = is_quorum_plus(member) or keeps_guild_admin(member)
    try:
        if quorum_plus and ga not in member.roles:
            if ga.permissions.administrator:  # safety: never hand out Administrator through a rank
                print("guild admin: role still has Administrator; not giving it automatically", flush=True)
                return False
            await member.add_roles(ga, reason="Guild Administrator: Quorum+")
            return "added"
        if not quorum_plus and ga in member.roles:
            await member.remove_roles(ga, reason="Guild Administrator: below Quorum")
            return "removed"
    except discord.HTTPException as ex:
        print(f"guild admin: couldn't update {member.id} ({ex})", flush=True)
    return False


async def sync_category(member, add_only=False):
    """Give the member the Authority category for their rank; drop categories that no longer fit."""
    g = member.guild
    rank = top_rank(member)
    key = category_for_rank(g, rank)
    want = category_role(g, key) if key else None
    have = [r for r in member.roles if r.id in CATEGORY_IDS]
    add = [want] if want is not None and want not in member.roles else []
    remove = [] if add_only else [r for r in have if r != want]
    try:
        if remove:
            await member.remove_roles(*remove, reason=CAT_REASON)
        if add:
            await member.add_roles(*add, reason=CAT_REASON)
    except discord.HTTPException as ex:
        print(f"category: couldn't update {member.id} ({ex})", flush=True)
        return False
    return bool(add or remove)


def schedule_category_sync(guild, member_id, delay=3):
    """Debounced: staff often swap ranks in two steps; sync once the member's roles settle."""
    t = CAT_TASKS.get(member_id)
    if t and not t.done():
        t.cancel()

    async def run():
        try:
            await asyncio.sleep(delay)
            m = guild.get_member(member_id)
            if m is not None:
                await sync_category(m)
                await sync_buster(m)
                await sync_guild_admin(m)
        except asyncio.CancelledError:
            pass
    CAT_TASKS[member_id] = asyncio.get_running_loop().create_task(run())


@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    if after.guild.id != GUILD_ID or after.bot or before.roles == after.roles:
        return
    changed = set(before.roles) ^ set(after.roles)
    if any(is_rank(after.guild, r) or r.id in CATEGORY_IDS for r in changed):
        schedule_category_sync(after.guild, after.id)


async def backfill_categories(guild):
    """Startup: every ranked member gets their category (adds only), Trustee+ get Buster Call, and Guild
    Administrator is reconciled (Quorum+ get it, anyone below Quorum loses it, owner/President keep it)."""
    n = b = 0
    for m in guild.members:
        if not m.bot and top_rank(m) is not None and await sync_category(m, add_only=True):
            n += 1
        if not m.bot and await sync_buster(m):
            b += 1
        ga = await sync_guild_admin(m) if not m.bot else False
        if ga == "added":
            print(f"guild admin: gave {m.id} Guild Administrator (Quorum+)", flush=True)
        elif ga == "removed":
            print(f"guild admin: removed Guild Administrator from {m.id} (below Quorum)", flush=True)
    if n:
        print(f"category: gave {n} member(s) their Authority category", flush=True)
    if b:
        print(f"buster call: gave {b} Trustee+ member(s) Buster Call", flush=True)
    elif buster_role(guild) is None:
        print("buster call: no role named Buster Call yet; /support posts without a ping", flush=True)


def rank_cooldown(member):
    """1 day for Executive; none for Quorum+ (and the owner/admins)."""
    g = member.guild
    q = rank_role(g, "Quorum")
    if member.id == g.owner_id or member.guild_permissions.administrator or (q is not None and member.top_role >= q):
        return 0
    return RANK_COOLDOWN


def restore_cooldowns():
    for uid, ts in STATE["cooldowns"].get("rank", {}).items():
        RANK_LAST[int(uid)] = max(RANK_LAST.get(int(uid), 0), float(ts))


@staff_gate("exec")
@bot.tree.command(name="rank", description="Set a member's Mushin rank and its Authority category")
@app_commands.describe(member="Who", rank="Their new rank")
@app_commands.choices(rank=[app_commands.Choice(name=n, value=n) for n in RANK_IDS])
@rank_at_least("Executive")
async def rank_cmd(inter: discord.Interaction, member: discord.Member, rank: app_commands.Choice[str]):
    g, u = inter.guild, inter.user
    if member.bot:
        return await inter.response.send_message("Bots don't hold ranks.", ephemeral=True)
    err = hierarchy_error(inter, member)
    if err:
        return await inter.response.send_message(err, ephemeral=True, allowed_mentions=NO_PINGS)
    new = rank_role(g, rank.value)
    if new is None:
        return await inter.response.send_message(f"I couldn't find the {rank.value} role.", ephemeral=True)
    if u.id != g.owner_id and new >= u.top_role:
        return await inter.response.send_message("You can only give ranks below your own.", ephemeral=True)
    if new >= g.me.top_role:
        return await inter.response.send_message("That rank is above my role, so I can't give it.", ephemeral=True)
    wait = rank_cooldown(u) - (time.time() - RANK_LAST.get(u.id, 0))
    if wait > 0:
        return await inter.response.send_message(f"Slow down: Executives can rank once a day. You can rank again "
                                                 f"<t:{int(time.time() + wait)}:R>.", ephemeral=True)
    old = top_rank(member)
    key = category_for_rank(g, new)
    cat = category_role(g, key) if key else None
    trav = role(g, "Traveler")
    roles = [r for r in member.roles if not r.is_default() and not is_rank(g, r) and r.id not in CATEGORY_IDS
             and r != trav]
    roles += [r for r in (new, cat) if r is not None]
    if old == new and (cat is None or cat in member.roles):
        return await inter.response.send_message(f"{member.mention} is already {new.mention}.", ephemeral=True,
                                                 allowed_mentions=NO_PINGS)
    await inter.response.defer(ephemeral=True)
    try:
        await member.edit(roles=roles, reason=f"/rank by {u}: {new.name}")
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't change their rank: {ex.text or ex}", ephemeral=True)
    RANK_LAST[u.id] = time.time()
    STATE["cooldowns"].setdefault("rank", {})[str(u.id)] = int(RANK_LAST[u.id])
    save_state()
    note = await roblox_set_category(member, key)
    await inter.followup.send(f"{member.mention} is now {new.mention}" + (f" ({cat.mention})" if cat else "") + "."
                              + (f"\n{note}" if note else ""), ephemeral=True, allowed_mentions=NO_PINGS)
    audit(u.id, "rank", member.id, f"{old.name if old else 'none'} → {new.name}")
    qlog(log_embed("Rank changed • 位", None, C.BLUE,
                   [("Member", f"{member.mention} ({member})"), ("From", old.mention if old else "no rank"),
                    ("To", new.mention), ("Authority", cat.mention if cat else "—"), ("By", u.mention)]))


# ───────────────────────── /role 授 ─────────────────────────
@staff_gate("exec")
@bot.tree.command(name="role", description="Give a member a server role, with a reason")
@app_commands.rename(target_role="role")
@app_commands.describe(member="Who", target_role="The role to give", reason="Why (kept in the logs)")
@rank_at_least("Executive")
async def role_cmd(inter: discord.Interaction, member: discord.Member, target_role: discord.Role, reason: str):
    g, u = inter.guild, inter.user
    owner = u.id == g.owner_id
    r = target_role
    msg = None
    if member.bot:
        msg = "Bots' roles can't be changed with /role."
    elif r.is_default() or r.managed or r.name.startswith("━"):
        msg = "That role can't be given."
    elif r.id in PROTECTED_ROLE_IDS or r.permissions.administrator:
        msg = "Administrator roles can't be given with /role."
    elif not owner and any(getattr(r.permissions, p, False) for p in DANGER_PERMS):
        msg = "That role has moderator permissions; only the server owner can give it."
    elif is_rank(g, r) or r.id in CATEGORY_IDS:
        msg = "Ranks and their categories go through **/rank**."
    elif r == buster_role(g):
        msg = "Buster Call is given automatically to Trustee and above."
    elif r == guild_admin_role(g):
        msg = "Guild Administrator is given automatically to Quorum and above."
    elif not owner and r >= u.top_role:
        msg = "You can only give roles below your own top role."
    elif r >= g.me.top_role:
        msg = "That role is above mine, so I can't give it."
    elif not owner and member.id == u.id:
        msg = "You can't give roles to yourself."
    elif r in member.roles:
        msg = f"{member.mention} already has {r.mention}."
    if msg:
        return await inter.response.send_message(msg, ephemeral=True, allowed_mentions=NO_PINGS)
    try:
        await member.add_roles(r, reason=f"/role by {u}: {reason}"[:500])
    except discord.HTTPException as ex:
        return await inter.response.send_message(f"Couldn't give the role: {ex.text or ex}", ephemeral=True)
    await inter.response.send_message(f"Gave {r.mention} to {member.mention}.", ephemeral=True,
                                      allowed_mentions=NO_PINGS)
    audit(u.id, "role", member.id, f"{r.name}: {reason}")
    qlog(log_embed("Role given • 授", None, C.BLUE, [("Member", f"{member.mention} ({member})"), ("Role", r.mention),
                                                     ("By", u.mention), ("Reason", reason)]))


# ───────────────────────── /support 救 ─────────────────────────
SUPPORT_TITLES = {"sos": "Mushin's SOS • 救", "asos": "Allied SOS • 救"}


def caller_id(e):
    f = next((f for f in e.fields if f.name == "Caller"), None)
    m = re.search(r"<@!?(\d+)>", f.value if f else "")
    return int(m[1]) if m else None


def support_embed(kind, member, details, server, roblox, alliance=None):
    e = embed(SUPPORT_TITLES[kind], f"{member.mention} needs support!\n\n**{details}**",
              "Support", RED if kind == "sos" else C.GREEN)
    e.add_field(name="Caller", value=f"{member.mention} • {member.display_name}"[:1024], inline=True)
    e.add_field(name="Roblox", value=roblox or "Not given", inline=True)
    e.add_field(name="Server", value=server or "Not given", inline=True)
    if alliance:
        e.add_field(name="Alliance", value=alliance, inline=False)
    e.add_field(name="Acknowledged (0)", value="—", inline=False)
    return e


class SupportView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Acknowledge", style=discord.ButtonStyle.primary, custom_id="mushin:sos_ack")
    async def ack(self, inter, button):
        e = inter.message.embeds[0]
        idx = next((i for i, f in enumerate(e.fields) if f.name.startswith("Acknowledged")), None)
        current = [] if idx is None or e.fields[idx].value == "—" else e.fields[idx].value.split(", ")
        if inter.user.mention in current:
            return await inter.response.send_message("You're already on the way list.", ephemeral=True)
        current.append(inter.user.mention)
        val = ", ".join(current)[:1024]
        if idx is None:
            e.add_field(name=f"Acknowledged ({len(current)})", value=val, inline=False)
        else:
            e.set_field_at(idx, name=f"Acknowledged ({len(current)})", value=val, inline=False)
        await inter.response.edit_message(embed=e)

    @discord.ui.button(label="Resolved", style=discord.ButtonStyle.secondary, custom_id="mushin:sos_done")
    async def done(self, inter, button):
        e = inter.message.embeds[0]
        tr = role(inter.guild, "Trustee")
        u = inter.user
        allowed = (u.id == caller_id(e) or u.id == inter.guild.owner_id or u.guild_permissions.administrator
                   or (tr is not None and u.top_role >= tr))
        if not allowed:
            return await inter.response.send_message("Only the caller or Trustee+ can close this.", ephemeral=True)
        e.title = (e.title or "") + " • Resolved"
        e.color = GREY
        e.add_field(name="Resolved by", value=u.mention, inline=False)
        await inter.response.edit_message(embed=e, view=None)


def alliance_of(member_id):
    names = [c["name"] for c in STATE["contracts"].values() if c.get("type") == "ally"
             and member_id in {int(x) for x in re.findall(r"<@!?(\d+)>", c.get("reps") or "")}]
    return ", ".join(names) or None


@bot.tree.command(name="support", description="Call for backup: sos for guild members, asos for allied representatives")
@app_commands.rename(kind="type", roblox_username="roblox_username")
@app_commands.describe(kind="sos (Mushin members) or asos (allied representatives)",
                       details="What's happening and what you need",
                       server="Your Rell Seas server (name, code or link) so people can find you",
                       roblox_username="Your Roblox username (so people can find you in game)")
@app_commands.choices(kind=[app_commands.Choice(name="sos", value="sos"),
                            app_commands.Choice(name="asos", value="asos")])
async def support(inter: discord.Interaction, kind: app_commands.Choice[str], details: str, server: str = "",
                  roblox_username: str = ""):
    g, u = inter.guild, inter.user
    boss = u.id == g.owner_id or u.guild_permissions.administrator
    rep = g.get_role(ALLY_REP_ROLE_ID) or role(g, ALLY_REP_ROLE)
    if kind.value == "sos" and not (boss or top_rank(u) is not None):
        return await inter.response.send_message("**sos** is for Mushin members. Allied representatives use **asos**.",
                                                 ephemeral=True)
    if kind.value == "asos" and not (boss or (rep is not None and rep in u.roles)):
        return await inter.response.send_message("**asos** is for allied representatives. Mushin members use **sos**.",
                                                 ephemeral=True)
    wait = SUPPORT_COOLDOWN - (time.time() - SUPPORT_LAST.get(u.id, 0))
    if wait > 0:
        return await inter.response.send_message(f"You just called for support. Try again in {int(wait) + 1}s.",
                                                 ephemeral=True)
    ch = chan(g, "support" if kind.value == "sos" else "reps")
    if ch is None:
        return await inter.response.send_message("The support channel is missing. Contact an Executive.",
                                                 ephemeral=True)
    linked = STATE["roblox"].get(str(u.id), {}).get("name")
    e = support_embed(kind.value, u, details[:1500], server[:200], roblox_username[:60] or linked,
                      alliance_of(u.id) if kind.value == "asos" else None)
    await inter.response.defer(ephemeral=True)
    bc = buster_role(g)
    try:
        if bc is not None:  # v1.4: every call pings Buster Call (Trustee+), nothing else
            await ch.send(content=bc.mention, embed=e, view=SupportView(),
                          allowed_mentions=discord.AllowedMentions(roles=[bc], users=False, everyone=False))
        else:
            await ch.send(embed=e, view=SupportView(), allowed_mentions=NO_PINGS)
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't post your call: {ex.text or ex}", ephemeral=True)
    SUPPORT_LAST[u.id] = time.time()
    await inter.followup.send(f"Support call posted in {ch.mention}.", ephemeral=True)
    qlog(log_embed(f"Support call • {kind.value}", None, AMBER,
                   [("Caller", f"{u.mention} ({u})"), ("Channel", ch.mention), ("Details", details)]))


# ───────────────────────── /info 録 ─────────────────────────
INFO_SECTIONS = (  # (field name, ROLE_CATS key)
    ("Faction", "faction"), ("Occupations", "jobs"), ("Fighting Style", "style"), ("Weapon Class", "weapon"),
    ("Player Type", "type"), ("Platform", "platform"), ("Region", "region"))


def info_embed(guild, m):
    rank = top_rank(m)
    key = category_for_rank(guild, rank)
    cat = category_role(guild, key) if key else None
    trav = role(guild, "Traveler")
    color = rank.color.value if rank and rank.color.value else C.BLUE
    e = embed(m.display_name[:256], None, "Records", color, author="Mushin's Records • 録")
    e.set_thumbnail(url=m.display_avatar.url)
    e.add_field(name="Rank", value=rank.mention if rank else (trav.mention if trav and trav in m.roles
                                                              else "Not in Mushin"), inline=True)
    e.add_field(name="Authority", value=cat.mention if cat else "—", inline=True)
    link = STATE["roblox"].get(str(m.id))
    e.add_field(name="Roblox Username", value=link["name"] if link else "Not linked yet", inline=True)
    if not ROBLOX_GROUP_ID:
        group = "Not set up yet"
    elif link:
        group = f"{CATEGORIES[key][3]}" if key else "Member"
    else:
        group = "Not linked yet"
    e.add_field(name="Mushin Roblox Group", value=group, inline=True)
    ally = alliance_of(m.id)
    if ally:
        e.add_field(name="Allied With", value=ally, inline=True)
    have = set(m.roles)
    for label, div in (("Staff", STAFF_DIVIDER), ("Honors", HONORS_DIVIDER), ("Mastery", MASTERY_DIVIDER),
                       ("Titles", SPECIAL_DIVIDER), ("Custom Roles", CUSTOM_DIVIDER)):
        rs = [r for r in divider_section(guild, div) if r in have]
        if rs:
            e.add_field(name=label, value=" ".join(r.mention for r in rs)[:1024], inline=False)
    for label, k in INFO_SECTIONS:
        if k not in C.ROLE_CATS:
            continue
        rs = [r for r in category_roles(guild, k) if r in have]
        if rs:
            e.add_field(name=label, value=" ".join(r.mention for r in rs)[:1024], inline=True)
    return e


@bot.tree.command(name="info", description="Show a member's Mushin card")
@app_commands.describe(member="Who (defaults to you)")
@rank_at_least("Traveler")
async def info_cmd(inter: discord.Interaction, member: discord.Member = None):
    m = member or inter.user
    await inter.response.send_message(embed=info_embed(inter.guild, m), ephemeral=True, allowed_mentions=NO_PINGS)


# ───────────────────────── /audit 査 ─────────────────────────
def audit_embed(guild, member, discord_entries=()):
    uid = member.id
    received = STATE["mwarns"].get(str(uid), [])
    given = [(int(t), w) for t, ws in STATE["mwarns"].items() for w in ws if w.get("by") == uid]
    now = time.time()
    strikes = [t for t in STATE["warns"].get(str(uid), []) if now - t < 86400]
    actions = [a for a in STATE["audit"] if a.get("u") == uid]
    e = embed(f"Audit • {member.display_name}"[:256], None, "Moderation", AMBER, author="Mushin's Audit • 査")
    lines = [f"**{i}.** {w['r'][:80]} • by <@{w['by']}> • <t:{w['t']}:R>" for i, w in enumerate(received, 1)]
    while lines and len("\n".join(lines)) > 1000:  # newest kept; Discord fields hold 1024
        lines.pop(0)
    e.add_field(name=f"Warnings received ({len(received)})", value="\n".join(lines) or "None", inline=False)
    lines = [f"• <@{t}>: {w['r'][:70]} • <t:{w['t']}:R>" for t, w in sorted(given, key=lambda x: x[1]["t"])[-5:]]
    e.add_field(name=f"Warnings given ({len(given)})", value="\n".join(lines) or "None", inline=False)
    e.add_field(name="AutoMod strikes (24h)", value=str(len(strikes)), inline=False)
    counts = defaultdict(int)
    for a in actions:
        counts[a["a"]] += 1
    head = ", ".join(f"{k} ×{v}" for k, v in sorted(counts.items(), key=lambda x: -x[1]))
    lines = [f"• **{a['a']}**" + (f" <@{a['t']}>" if a.get("t") else "") + (f" • {a['d'][:60]}" if a.get("d") else "")
             + f" • <t:{a['ts']}:R>" for a in actions[-8:]]
    e.add_field(name=f"Through Transponder Snail ({len(actions)})",
                value=(((head + "\n") if head else "") + ("\n".join(lines) or "None"))[:1024] if actions else "None",
                inline=False)
    dcounts = defaultdict(int)
    for name, _, _ in discord_entries:
        dcounts[name] += 1
    dl = [f"• **{n}** {tgt} • <t:{ts}:R>" for n, tgt, ts in list(discord_entries)[:6]]
    e.add_field(name=f"Directly in Discord ({len(discord_entries)})",
                value=(", ".join(f"{k} ×{v}" for k, v in sorted(dcounts.items(), key=lambda x: -x[1])) + "\n"
                       + "\n".join(dl))[:1024] if discord_entries else "None", inline=False)
    return e


@staff_gate("trustee")
@bot.tree.command(name="audit", description="A member's moderation and admin actions, and warnings given and received")
@app_commands.describe(member="Who")
@rank_at_least("Trustee")
async def audit_cmd(inter: discord.Interaction, member: discord.Member):
    await inter.response.defer(ephemeral=True)
    await state_ready()
    entries = []
    try:
        async for en in inter.guild.audit_logs(limit=100, user=member):
            name = en.action.name.replace("_", " ") if isinstance(en.action, AL) else str(en.action)
            tgt = _mention(en.target) if en.target is not None and not isinstance(en.target, discord.Guild) else ""
            entries.append((name, tgt[:60], int(en.created_at.timestamp())))
    except (discord.HTTPException, AttributeError) as ex:
        print(f"audit: couldn't read the audit log ({ex})", flush=True)
    await inter.followup.send(embed=audit_embed(inter.guild, member, entries), ephemeral=True,
                              allowed_mentions=NO_PINGS)


# ───────────────────────── /event 祭 & /giveaway 賞 ─────────────────────────
EVENT_TITLE = "Mushin's Event • 祭"
GIVEAWAY_TITLE = "Mushin's Giveaway • 賞"
EVENT_TYPES = ["Game Night", "Movie Night", "Training", "Raid", "Boss Hunt", "Tournament", "PvP Session", "Meetup",
               "Other"]
TZ_CHOICES = {"Central (CT)": "America/Chicago", "Eastern (ET)": "America/New_York", "Mountain (MT)": "America/Denver",
              "Pacific (PT)": "America/Los_Angeles", "UK (GMT/BST)": "Europe/London", "Central Europe (CET)":
              "Europe/Paris", "UTC": "UTC"}
EVENT_PING_ROLE = "[🔔] Events & Gamenights"
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"], 1)}


def parse_when(date_text, time_text, tz_name=CENTRAL, now=None):
    """'Dec 14' / '12/14' / '2026-12-14' / 'today' / 'tomorrow' / 'saturday' + '8 PM' / '20:30' -> unix time or None."""
    from zoneinfo import ZoneInfo
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo(CENTRAL)
    now = now or dt.datetime.now(tz)
    d = (date_text or "").strip().lower().replace(",", " ")
    t = (time_text or "").strip().lower().replace(".", "")
    day = None
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    if d in ("", "today", "tonight"):
        day = now.date()
    elif d == "tomorrow":
        day = now.date() + dt.timedelta(days=1)
    elif d[:3] in [x[:3] for x in days] and not re.search(r"\d", d):
        want = [x[:3] for x in days].index(d[:3])
        day = now.date() + dt.timedelta(days=(want - now.weekday()) % 7)
    else:
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", d)
        if m:
            y, mo, da = int(m[1]), int(m[2]), int(m[3])
        else:
            m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", d)
            if m:
                mo, da, y = int(m[1]), int(m[2]), (int(m[3]) if m[3] else None)
            else:
                m = re.fullmatch(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s+(\d{4}))?", d) or \
                    re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*(?:\s+(\d{4}))?", d)
                if not m:
                    return None
                a, b = m[1], m[2]
                mon, da = (a, b) if a.isalpha() else (b, a)
                if mon not in MONTHS:
                    return None
                mo, da, y = MONTHS[mon], int(da), (int(m[3]) if m[3] else None)
            if y is not None and y < 100:
                y += 2000
        try:
            day = dt.date(y or now.year, mo, da)
        except ValueError:
            return None
        if y is None and day < now.date():
            day = dt.date(now.year + 1, mo, da)
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|a|p)?", t.replace(" ", "") if t else "")
    if t in ("noon",):
        hh, mm = 12, 0
    elif t in ("midnight",):
        hh, mm = 0, 0
    elif m:
        hh, mm = int(m[1]), int(m[2] or 0)
        ap = (m[3] or "")[:1]
        if ap == "p" and hh < 12:
            hh += 12
        if ap == "a" and hh == 12:
            hh = 0
        if hh > 23 or mm > 59:
            return None
    else:
        return None
    return int(dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz).timestamp())


def event_staff():
    async def predicate(inter: discord.Interaction):
        u, g = inter.user, inter.guild
        tr, ec = role(g, "Trustee"), role(g, "[-] Events Coordinator")
        if (u.id == g.owner_id or u.guild_permissions.administrator or (tr and u.top_role >= tr)
                or (ec and ec in u.roles)):
            return True
        await inter.response.send_message("You need Trustee or higher, or Events Coordinator, for this.",
                                          ephemeral=True)
        return False
    return app_commands.check(predicate)


def event_embed(etype, host, when_ts, date_text, time_text, tz_label, details):
    e = embed(EVENT_TITLE, f"**{etype}** hosted by {host.mention}\n\n{details}"[:4000], "Events")
    when = f"<t:{when_ts}:F> (<t:{when_ts}:R>)" if when_ts else f"{date_text} {time_text} {tz_label}".strip()
    e.add_field(name="When", value=when, inline=True)
    e.add_field(name="Host", value=host.mention, inline=True)
    e.add_field(name="Going (0)", value="—", inline=False)
    return e


class EventView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Going", style=discord.ButtonStyle.primary, custom_id="mushin:event_going")
    async def going(self, inter, button):
        e = inter.message.embeds[0]
        idx = next((i for i, f in enumerate(e.fields) if f.name.startswith("Going")), None)
        current = [] if idx is None or e.fields[idx].value == "—" else e.fields[idx].value.split(", ")
        if inter.user.mention in current:
            current.remove(inter.user.mention)  # pressing again takes you off the list
        else:
            current.append(inter.user.mention)
        val = ", ".join(current)[:1024] or "—"
        if idx is None:
            e.add_field(name=f"Going ({len(current)})", value=val, inline=False)
        else:
            e.set_field_at(idx, name=f"Going ({len(current)})", value=val, inline=False)
        await inter.response.edit_message(embed=e)


@staff_gate("event")
@bot.tree.command(name="event", description="Announce a guild event in 祭・events")
@app_commands.rename(etype="type")
@app_commands.describe(etype="What kind of event", host="Who's hosting", time="e.g. 8 PM or 20:30",
                       date="e.g. Dec 14, 12/14, Saturday or tomorrow", details="What's happening and where to meet",
                       timezone="The time zone of the time you typed (default Central)",
                       ping="Ping the Events & Gamenights role (default yes; pick False for no ping)")
@app_commands.choices(etype=[app_commands.Choice(name=t, value=t) for t in EVENT_TYPES],
                      timezone=[app_commands.Choice(name=k, value=v) for k, v in TZ_CHOICES.items()])
@event_staff()
async def event_cmd(inter: discord.Interaction, etype: app_commands.Choice[str], host: discord.Member, time: str,
                    date: str, details: str, timezone: app_commands.Choice[str] = None, ping: bool = True):
    tzv = timezone.value if timezone else CENTRAL
    tzl = timezone.name if timezone else "Central (CT)"
    ts = parse_when(date, time, tzv)
    ch = chan(inter.guild, "events")
    e = event_embed(etype.value, host, ts, date, time, tzl, details)
    r = role(inter.guild, EVENT_PING_ROLE) if ping else None
    await inter.response.defer(ephemeral=True)
    try:
        await ch.send(content=r.mention if r else None, embed=e, view=EventView(),
                      allowed_mentions=discord.AllowedMentions(roles=[r], users=False, everyone=False) if r
                      else NO_PINGS)
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't post the event: {ex.text or ex}", ephemeral=True)
    await inter.followup.send(f"Event posted in {ch.mention}." + ("" if ts else " I couldn't read that date/time, so "
                                                                 "it's shown as typed."), ephemeral=True)
    audit(inter.user.id, "event", host.id, f"{etype.value} {date} {time}")
    qlog(log_embed("Event posted", None, C.BLUE, [("Type", etype.value), ("Host", host.mention),
                                                  ("By", inter.user.mention)]))


def giveaway_embed(g, ended=False):
    e = embed(GIVEAWAY_TITLE + (" • Ended" if ended else ""), f"**{g['prize']}**" +
              (f"\n\n{g['details']}" if g.get("details") else ""), "Giveaways", GREY if ended else C.BLUE)
    e.add_field(name="Ends" if not ended else "Ended", value=f"<t:{g['end']}:F> (<t:{g['end']}:R>)", inline=True)
    e.add_field(name="Winners", value=str(g["w"]) if not ended else
                (", ".join(f"<@{w}>" for w in g.get("winners", [])) or "No valid entries"), inline=True)
    e.add_field(name="Host", value=f"<@{g['host']}>", inline=True)
    reqs = []
    if g.get("role"):
        reqs.append(f"<@&{g['role']}>")
    if g.get("req"):
        reqs.append(g["req"])
    e.add_field(name="Requirements", value="\n".join(reqs) or "None", inline=False)
    e.add_field(name="Entries", value=str(len(g.get("e", []))), inline=True)
    return e


class GiveawayButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:gw:(?P<gid>\d+)"):
    def __init__(self, gid):
        super().__init__(discord.ui.Button(label="Enter", style=discord.ButtonStyle.primary, emoji="🎉",
                                           custom_id=f"mushin:gw:{gid}"))
        self.gid = str(gid)

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["gid"])

    async def callback(self, inter):
        await state_ready()
        g = STATE["giveaways"].get(self.gid)
        if g is None or g.get("done"):
            return await inter.response.send_message("This giveaway has ended.", ephemeral=True)
        if g.get("role") and not any(r.id == g["role"] for r in inter.user.roles):
            return await inter.response.send_message(f"You need <@&{g['role']}> to enter.", ephemeral=True,
                                                     allowed_mentions=NO_PINGS)
        uid = inter.user.id
        if uid in g["e"]:
            g["e"].remove(uid)
            note = "You left the giveaway."
        else:
            g["e"].append(uid)
            note = "You're entered. Good luck!"
        save_state()
        await inter.response.edit_message(embed=giveaway_embed(g))
        await inter.followup.send(note, ephemeral=True)


def giveaway_view(gid):
    v = discord.ui.View(timeout=None)
    v.add_item(GiveawayButton(gid))
    return v


async def draw_giveaway(gid, reroll=False):
    g = STATE["giveaways"].get(gid)
    guild = bot.get_guild(GUILD_ID)
    if g is None or guild is None:
        return None
    pool = []
    for uid in g.get("e", []):
        m = guild.get_member(uid)
        if m is None or m.bot or (g.get("role") and not any(r.id == g["role"] for r in m.roles)):
            continue
        if reroll and uid in g.get("winners", []):
            continue
        pool.append(uid)
    import random
    winners = random.sample(pool, min(g["w"], len(pool)))
    g["winners"], g["done"] = winners, True
    if not reroll:
        g["end"] = min(g["end"], int(time.time()))
    save_state()
    ch = guild.get_channel(g["ch"])
    if ch is None:
        return winners
    try:
        msg = ch.get_partial_message(int(gid))
        await msg.edit(embed=giveaway_embed(g, ended=True), view=None)
        if winners:
            text = ", ".join(f"<@{w}>" for w in winners)
            await msg.reply(f"🎉 {'New winner' if reroll else 'Congratulations'}: {text}! You won **{g['prize']}**. "
                            f"Contact <@{g['host']}> to claim it.",
                            allowed_mentions=discord.AllowedMentions(users=[discord.Object(w) for w in winners],
                                                                     roles=False, everyone=False))
        else:
            await msg.reply("The giveaway ended with no valid entries.", allowed_mentions=NO_PINGS)
    except discord.HTTPException as ex:
        print(f"giveaway: couldn't finish {gid} ({ex})", flush=True)
    return winners


async def giveaway_loop():
    while True:
        try:
            await asyncio.sleep(15)
            now = time.time()
            try:
                await expire_missions(now)
            except Exception as ex:
                print(f"mission: expiry error {type(ex).__name__}: {ex}", flush=True)
            for gid, g in list(STATE["giveaways"].items()):
                if not g.get("done") and g.get("end", 0) <= now:
                    await draw_giveaway(gid)
                elif g.get("done") and now - g.get("end", now) > 14 * 86400:
                    STATE["giveaways"].pop(gid, None)
                    save_state()
        except asyncio.CancelledError:
            return
        except Exception as ex:
            print(f"giveaway: loop error {type(ex).__name__}: {ex}", flush=True)


giveaway = app_commands.Group(name="giveaway", description="Run a giveaway in 祭・events")
giveaway = staff_gate("event")(giveaway)


@giveaway.command(name="start", description="Start a giveaway")
@app_commands.describe(prize="What they win", winners="How many winners (1-20)", duration="How long, e.g. 30m, 1h, 2d",
                       host="Who's giving it away (defaults to you)", requirements="Anything entrants must do",
                       required_role="Only members with this role can enter", details="Extra details",
                       ping="Ping the Events & Gamenights role (default yes; pick False for no ping)")
@event_staff()
async def giveaway_start(inter: discord.Interaction, prize: str, winners: app_commands.Range[int, 1, 20],
                         duration: str, host: discord.Member = None, requirements: str = "",
                         required_role: discord.Role = None, details: str = "", ping: bool = True):
    d = parse_duration(duration)
    if d is None or d > dt.timedelta(days=30) or d < dt.timedelta(minutes=1):
        return await inter.response.send_message("Use a duration from 1m to 30d, like 30m, 1h or 2d.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    await state_ready()
    ch = chan(inter.guild, "events")
    g = {"ch": ch.id, "prize": prize[:200], "w": int(winners), "end": int(time.time() + d.total_seconds()),
         "host": (host or inter.user).id, "req": requirements[:500], "details": details[:1000],
         "role": required_role.id if required_role and not required_role.is_default() else None, "e": []}
    r = role(inter.guild, EVENT_PING_ROLE) if ping else None
    try:
        msg = await ch.send(content=r.mention if r else None, embed=giveaway_embed(g),
                            allowed_mentions=discord.AllowedMentions(roles=[r], users=False, everyone=False) if r
                            else NO_PINGS)
        await msg.edit(view=giveaway_view(msg.id))
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't post the giveaway: {ex.text or ex}", ephemeral=True)
    STATE["giveaways"][str(msg.id)] = g
    save_state()
    await inter.followup.send(f"Giveaway started in {ch.mention}. It ends <t:{g['end']}:R>.", ephemeral=True)
    audit(inter.user.id, "giveaway", None, prize)
    qlog(log_embed("Giveaway started", None, C.BLUE, [("Prize", prize), ("Winners", str(winners)),
                                                      ("Ends", f"<t:{g['end']}:F>"), ("By", inter.user.mention)]))


def _gid_from(text):
    m = re.search(r"(\d{15,25})\s*$", (text or "").strip())
    return m[1] if m else None


@giveaway.command(name="end", description="End a giveaway now and draw the winners")
@app_commands.describe(message_id="The giveaway message's ID or link")
@event_staff()
async def giveaway_end(inter: discord.Interaction, message_id: str):
    gid = _gid_from(message_id)
    g = STATE["giveaways"].get(gid or "")
    if g is None or g.get("done"):
        return await inter.response.send_message("That isn't a running giveaway.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    w = await draw_giveaway(gid)
    await inter.followup.send(f"Giveaway ended with {len(w or [])} winner(s).", ephemeral=True)


@giveaway.command(name="reroll", description="Draw new winners for an ended giveaway")
@app_commands.describe(message_id="The giveaway message's ID or link")
@event_staff()
async def giveaway_reroll(inter: discord.Interaction, message_id: str):
    gid = _gid_from(message_id)
    g = STATE["giveaways"].get(gid or "")
    if g is None or not g.get("done"):
        return await inter.response.send_message("That isn't an ended giveaway.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    w = await draw_giveaway(gid, reroll=True)
    await inter.followup.send(f"Rerolled: {len(w or [])} new winner(s).", ephemeral=True)


bot.tree.add_command(giveaway)


# ───────────────────────── /wiki 典 & /verify 証 (waiting) ─────────────────────────
WIKI_TYPES = ["Weapon", "Fighting Style", "Devil Fruit", "Haki", "Island", "Boss", "Item", "NPC", "Other"]


@bot.tree.command(name="wiki", description="Look something up on the official Rell Seas wiki (coming soon)")
@app_commands.rename(wtype="type")
@app_commands.describe(wtype="What to look up", query="Name to search for")
@app_commands.choices(wtype=[app_commands.Choice(name=t, value=t) for t in WIKI_TYPES])
async def wiki(inter: discord.Interaction, wtype: app_commands.Choice[str], query: str = ""):
    e = embed("Mushin's Wiki • 典", "*Coming Soon*\n\nThe official Rell Seas wiki isn't live yet. Once it is, "
              f"**/wiki** will look up {wtype.name.lower()} info here.", "Wiki", C.GREEN)
    await inter.response.send_message(embed=e, ephemeral=True)


def verify_embed():
    return embed("Mushin's Verification • 証",
                 "*Coming Soon*\n\nThe Mushin Roblox group isn't set up yet, so verification isn't open.\n\n"
                 "**Once it's live**\n\n• Use **/verify** with your Roblox username.\n\n"
                 "• Request to join the Mushin Roblox group.\n\n"
                 "• Press **Join Mushin** in 申・apply. I'll accept your request and give you Associate and your "
                 "Authority category.", "Verification")


@bot.tree.command(name="verify", description="Link your Roblox account (opens when the Mushin Roblox group is ready)")
@app_commands.describe(roblox_username="Your Roblox username")
async def verify(inter: discord.Interaction, roblox_username: str):
    if not ROBLOX_GROUP_ID:
        return await inter.response.send_message(embed=verify_embed(), ephemeral=True)
    await inter.response.defer(ephemeral=True)
    rb = await roblox_lookup(roblox_username.strip())
    if rb is None:
        return await inter.followup.send("I couldn't find that Roblox username. Check the spelling.", ephemeral=True)
    STATE["roblox"][str(inter.user.id)] = {"name": rb["name"], "id": rb["id"], "pending": True,
                                           "t": int(time.time())}
    save_state()
    await inter.followup.send(f"Linked **{rb['name']}**. Now request to join the Mushin Roblox group, then press "
                              f"**Join Mushin** in <#{CH['apply']}>.", ephemeral=True)


# ───────────────────────── /mastery 極 (v1.4) ─────────────────────────
MASTERY_TITLE = "Mushin's Mastery • 極"
# (occupation as Joshua names it, occupation role id or None, mastery role name, mastery role id); live ids, Dec 11
MASTERIES = (
    ("Chef", 1579897221271396522, "Lord of Gluttony", 1580840950089912320),               # role: Cooking
    ("Navigator", 1579896670684971099, "Six Eyes", 1580840952547774536),                 # role: Navigation
    ("Blacksmith", 1579896613009096835, "Excalibur Creator", 1580840955085455380),       # role: Crafting
    ("Doctor", 1571652685055270962, "Reversed Cursed Technique", 1580840957157580880),   # role: Doctor
    ("Fisher", 1579896757096022188, "Legendary Fisherman", 1580840960034869310),         # role: Fishing
    ("Miner", 1579896703706734744, "Stone Hashira", 1580840962098339931),                # role: Mining
    ("Woodcutting", 1579896727228653598, "Cleave & Dismantle", 1580840964874829884),     # role: Woodcutting
    ("Thief", 1579896784581435432, "Sin of Greed", 1580840967718572074),                 # role: Thieving
    ("Shipwright", SHIPWRIGHT_ID, "Pluton's Architect", 1580840972009611295),            # role: Shipwright (Dec 11)
)


def holders(guild, r):
    """Members holding role r, counted live from the member cache (needs the Server Members intent)."""
    return sum(1 for m in guild.members if not m.bot and r in m.roles)


def mastery_embed(guild):
    lines = []
    for occ_name, occ_id, m_name, m_id in MASTERIES:
        occ = guild.get_role(occ_id) if occ_id else None
        mr = guild.get_role(m_id) or role(guild, m_name)
        n = holders(guild, mr) if mr else 0
        lines.append(f"{occ.mention if occ else occ_name} [{mr.mention if mr else m_name}] | "
                     f"{n} Holder{'' if n == 1 else 's'}")
    text = "\n\n".join(lines)
    if SAFE_INTENTS:
        text += "\n\n*Holder counts are off: the Server Members intent is disabled.*"
    return embed(MASTERY_TITLE, text, "Mastery")


@bot.tree.command(name="mastery", description="Every occupation, its mastery role and how many members hold it")
async def mastery_cmd(inter: discord.Interaction):
    g = inter.guild
    if not SAFE_INTENTS and getattr(g, "chunked", True) is False:
        try:
            await g.chunk()
        except discord.HTTPException:
            pass
    await inter.response.send_message(embed=mastery_embed(g), ephemeral=True, allowed_mentions=NO_PINGS)


# ───────────────────────── /commands 令 (v1.4) ─────────────────────────
COMMANDS_TITLE = "Mushin's Commands • 令"
REQ_LABELS = {  # who can use it; {Role} becomes a role mention (embeds never ping)
    "all": "Everyone", "traveler": "{Traveler}+", "member": "{Associate}+", "rep": "{Allied Representative}",
    "trustee": "{Trustee}+", "event": "{Trustee}+ or {[-] Events Coordinator}", "exec": "{Executive}+",
    "quorum": "{Quorum}+",
}
# (command, who, description) in Joshua's wording; the order is the order shown
COMMAND_HELP = (
    ("/commands", "all", "Shows every command you can use."),
    ("/mastery", "all", "Shows every occupation (Doctor, Crafting, Cooking, Navigation, Mining, Woodcutting, Fishing, "
                        "Thieving and Shipwright), its mastery role and how many members hold it."),
    ("/wiki", "all", "Looks up info on the official Rell Seas wiki. Coming soon."),
    ("/verify", "all", "Links your Roblox account to Mushin. Coming soon."),
    ("/info", "traveler", "Shows the user's Mushin card. Rank, Authority, Roblox username and roles."),
    ("/support sos", "member", "Calls Mushin for backup. Pings Buster Call in the support channel."),
    ("/support asos", "rep", "Calls Mushin for backup as an ally. Pings Buster Call in the representatives channel."),
    ("/mission", "trustee", "Assigns Mushin a mission in the mission board. Missions delete after 12 hours."),
    ("/bounty", "trustee", "Puts a bounty on a player and adds them to the enemies list. DMs them if "
                          "they're in the server."),
    ("/audit", "trustee", "Shows the user's moderation history and warnings. Warnings received, warnings given, "
                          "AutoMod strikes and staff actions."),
    ("/event", "event", "Announces an event in the events channel. Pings the event role unless you pick no."),
    ("/giveaway start", "event", "Starts a giveaway in the events channel. Pings the event role unless you pick no."),
    ("/giveaway end", "event", "Ends a giveaway early and picks the winners."),
    ("/giveaway reroll", "event", "Picks new winners for a giveaway that ended."),
    ("/rank", "exec", "Ranks the user in the discord and Roblox group. Usually used for promotions or terminations."),
    ("/role", "exec", "Gives the user a role with a reason. Usually used for mastery and custom roles."),
    ("/warn", "exec", "Warns the user and DMs them. 3 warnings is a 1 hour timeout and 5 warnings goes to the Quorum."),
    ("/unwarn", "exec", "Clears the user's warnings and AutoMod strikes and DMs them."),
    ("/timeout", "exec", "Times out the user for up to 28 days and DMs them."),
    ("/untimeout", "exec", "Removes the user's timeout and DMs them."),
    ("/kick", "exec", "DMs the user, then kicks them from the server."),
    ("/purge", "exec", "Deletes up to 100 recent messages in the channel. Panels are never deleted."),
    ("/slowmode", "exec", "Sets slowmode in a channel. 0 turns it off."),
    ("/lock", "exec", "Locks a channel so only Executive+ can talk."),
    ("/unlock", "exec", "Unlocks a locked channel."),
    ("/sticky set", "exec", "Keeps a message at the bottom of the channel."),
    ("/sticky remove", "exec", "Removes the channel's sticky message."),
    ("/ban", "quorum", "DMs the user, then bans them from the server."),
    ("/unban", "quorum", "Unbans a user by their ID."),
    ("/contract", "quorum", "Creates, modifies or terminates a contract with an ally, enemy or other organization. "
                            "Shows on the allies or enemies board."),
)


def req_label(guild, req):
    def sub(m):
        r = role(guild, m[1])
        return r.mention if r else "@" + m[1]
    return re.sub(r"\{([^}]+)\}", sub, REQ_LABELS[req])


def can_use(member, req):
    """Mirrors each command's own permission check."""
    g = member.guild
    if member.id == g.owner_id or member.guild_permissions.administrator or req == "all":
        return True
    at_least = lambda name: (lambda r: r is not None and member.top_role >= r)(role(g, name))
    if req == "traveler":
        return at_least("Traveler")
    if req == "member":
        return top_rank(member) is not None
    if req == "rep":
        rep = g.get_role(ALLY_REP_ROLE_ID) or role(g, ALLY_REP_ROLE)
        return rep is not None and rep in member.roles
    if req == "event":
        ec = role(g, "[-] Events Coordinator")
        return at_least("Trustee") or (ec is not None and ec in member.roles)
    return at_least({"trustee": "Trustee", "exec": "Executive", "quorum": "Quorum"}[req])


def command_lines(member):
    g = member.guild
    return [f"• {cmd} [{req_label(g, req)}]\n{desc}" for cmd, req, desc in COMMAND_HELP if can_use(member, req)]


def commands_messages(member):
    """Embeds for /commands, split under Discord's limits (4096 per embed, 6000 per message)."""
    embeds, cur = [], ""
    for line in command_lines(member):
        if cur and len(cur) + 2 + len(line) > 3900:
            embeds.append(cur)
            cur = line
        else:
            cur = f"{cur}\n\n{line}" if cur else line
    if cur:
        embeds.append(cur)
    out, msg, size = [], [], 0
    for i, text in enumerate(embeds):
        e = embed(COMMANDS_TITLE if i == 0 else None, text, "Commands")
        if msg and size + len(e) > EMBED_TOTAL:
            out.append(msg)
            msg, size = [], 0
        msg.append(e)
        size += len(e)
    if msg:
        out.append(msg)
    return out


@bot.tree.command(name="commands", description="Shows every command you can use")
async def commands_cmd(inter: discord.Interaction):
    msgs = commands_messages(inter.user)
    await inter.response.send_message(embeds=msgs[0], ephemeral=True, allowed_mentions=NO_PINGS)
    for extra in msgs[1:]:
        await inter.followup.send(embeds=extra, ephemeral=True, allowed_mentions=NO_PINGS)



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
    await dm_consequence(m, "automod" if delete else "automod_kept", channel=msg.channel.mention, reason=reason,
                         action=action.split(" (")[0], n=len(warns))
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
    if by_bot and (reason in BOT_REASONS or reason.startswith(("/rank by ", "/role by "))):
        return  # the button or command logged it already, with who ran it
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
    bot.add_dynamic_items(RuleButton, RoleCatButton, RoleSelect, InfoButton, EntryButton, BoardSelect,
                          BoardPageButton, GiveawayButton, ContractAgreementButton)
    bot.add_view(MissionView())
    bot.add_view(SupportView())
    bot.add_view(EventView())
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
        restore_cooldowns()
        await restore_stickies()
        g = bot.get_guild(GUILD_ID)
        if g is not None:
            for step, fn in (("contract board", migrate_boards), ("categories", backfill_categories),
                             ("missions", adopt_missions)):
                try:
                    await fn(g)
                except Exception as ex:  # a v1.3 step must never stop the bot from starting
                    print(f"startup: {step} failed ({type(ex).__name__}: {ex})", flush=True)
        asyncio.get_running_loop().create_task(giveaway_loop())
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
