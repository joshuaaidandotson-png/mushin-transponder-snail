"""Transponder Snail — Mushin Guild bot (Rell Seas). v1.5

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
v1.5: Join Mushin sends a join request (three questions by DM; closed DMs get a private note to turn them on) that
Quorum+ approve or deny in 聖・mary-geoise (approvals are welcomed in 議・guild-hall; the result goes to the applicant by
DM); AutoMod without the slur and emoji-wall rules, with owner-only settings; booster perks for Divine General
and Quorum+ (personal voice chats in the Voice category, one custom role, booster-only giveaways, double entries told
privately); districts (Shogun set by Quorum+); /guild → Terminate; personal voice chats are named 神・<their name>;
and the commands folded into private panels: /admin /guild /events /booster /district /mushin, with /support
standalone.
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
    "announcements": 1571648329442525204,
    "lounge": 1571648437919678545,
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
    "mary": 1580882849467342938,  # 聖・mary-geoise (v1.5: join requests for Quorum+ review)
    "hall": 1571649068768174080,  # 議・guild-hall (v1.5 revision 2: approved members are welcomed here)
}
KEY_ROLE_ID = 1579752546153664572
KEY_ROLE = "Mushin Key"
RELL_PING_ROLE = "[🔔] Rell Updates"
ALLY_REP_ROLE = "Allied Representative"
RANKS = ["Associate", "Agent", "Enforcer", "Trustee", "Executive", "Quorum", "Vice-President", "President"]
STAFF_ROLES = {"President", "Vice President", "Vice-President", "Quorum", "Executive", "[+] Guild Administrator"}
HERE = os.path.dirname(os.path.abspath(__file__))
WELCOME_BANNER = "02-welcome.png"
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
LOG_VERSION = "v1.5"  # log embeds; panels carry their own footer version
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
# v1.5
VOICE_CATEGORY_ID = 1571647626082783272   # "Voice": personal voice chats copy its access (who can see and join)
APP_ANSWER_SECS = 600                     # revision 3: time to answer each join question in DMs
BOOSTER_ROLE = "Divine General"           # the Server Booster role, renamed at deploy (Discord gives/removes it)
DIVINE_DIVIDER = "神・Divine"              # divider the custom booster roles sit under (created at deploy)
PVC_EMPTY_SECS = 300                      # personal voice chats close after 5 minutes with nobody in them
PVC_NAME_MAX = 90
PVC_PREFIX = "神・"                         # rev 4: personal voice chats are named 神・<name the booster typed>
CROLE_NAME_MAX = 32
DISTRICT_NAME_MAX = 30
# revision 2: a Shogun (district captain) is given only by Quorum+, to anyone (no rank needed), and runs the district
DISTRICT_CHANNELS = (("announcements", "告・announcements"), ("chat", "話・chat"), ("missions", "命・missions"),
                     ("information", "報・information"))
DISTRICT_READ_ONLY = {"announcements", "missions", "information"}   # members read; the Shogun and Quorum+ post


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


def panel_banner(e, filename):
    e.set_image(url=f"attachment://{filename}")
    return discord.File(os.path.join(HERE, "assets", filename), filename=filename)


def retain_banner_reference(message, e):
    # Preserve the attachment association when editing banner-bearing embeds in place.
    url = e.image.url
    if not url:
        return
    for item in message.attachments:
        if url.split("?", 1)[0].endswith("/" + item.filename):
            e.set_image(url=f"attachment://{item.filename}")
            break


def role(guild, name):
    return discord.utils.get(guild.roles, name=name)


RANK_RENAMES = {"President": "Emperor", "Vice President": "Duke", "Executive": "Paladin",
                "Trustee": "Vanguard", "Enforcer": "Knight", "Agent": "Squire", "Associate": "Page"}


def is_rank(guild, r):
    """Recognize the exact ladder roles; unrelated or district roles never confer rank."""
    return isinstance(r, discord.Role) and not r.managed and r.id in RANK_IDS.values()


def rank_role(guild, name):
    rid = RANK_IDS.get(name)
    return (guild.get_role(rid) if rid else None) or role(guild, RANK_RENAMES.get(name, name)) or role(guild, name) or role(guild, name.replace(" ", "-"))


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
                 "cooldowns": {},   # "rank" -> {member id: last /rank time} (survives restarts)
                 # v1.5
                 "apps": {},        # member id -> {"msg": card id, "t": time} while a join request waits for review
                 "pvc": {},         # voice channel id -> {"o": owner id, "t": created, "e": empty since or None}
                 "croles": {},      # member id -> their custom (Divine) role id
                 "districts": {},   # district id -> {"name", "role", "cat", "ch": {key: id}, "shogun", "t", "by"}
                 # v1.5 revision 2
                 "automod": {},     # AutoMod settings the owner changed (rule -> values); unset = defaults
                 "stats": {}}       # Retired feature: preserve old counters during state migrations; no new collection.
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
    """v1.5: Join Mushin no longer gives Associate. Revision 3: it asks the three join questions by DM (closed DMs get a
    private note to turn them on) and posts the answers as a join request in 聖・mary-geoise for Quorum+."""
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
        if m.id in APP_ACTIVE:
            return await inter.response.send_message(C.JOIN_ANSWERING, ephemeral=True)
        if str(m.id) in STATE["apps"]:
            return await inter.response.send_message(C.JOIN_PENDING, ephemeral=True)
        APP_ACTIVE.add(m.id)  # held while the DM goes out, so a double press can't start two conversations
        await inter.response.defer(ephemeral=True)
        try:
            dm = await m.send(embed=join_question_embed(0, intro=True))
        except (discord.HTTPException, AttributeError):
            APP_ACTIVE.discard(m.id)
            return await inter.followup.send(C.JOIN_DMS_CLOSED, ephemeral=True)
        await inter.followup.send(C.JOIN_CHECK_DMS, ephemeral=True)
        APP_TASKS[m.id] = asyncio.get_running_loop().create_task(run_dm_application(g, m, dm.channel))


# ───────────────────────── join requests 申 (v1.5, revision 3) ─────────────────────────
# The questions and the result go by DM (Joshua, Dec 13 5:08 PM): no modal, no threads. The approved member
# is still welcomed in 議・guild-hall. A conversation in DMs doesn't survive a restart: the member presses Join again.
APP_ACTIVE = set()    # members answering the join questions in DMs right now
APP_TASKS = {}
APP_LOCK = asyncio.Lock()


def join_question_embed(i, intro=False):
    n, q, _ = C.JOIN_QUESTIONS[i]
    text = (C.JOIN_DM_INTRO + "\n\n" if intro else "") + f"**{n}. {q}**"
    return embed(C.JOIN_REQUEST_TITLE, text, "Apply")


async def run_dm_application(guild, member, channel):
    """Ask the three questions in DMs, one reply each, then post the request. Question Ⅰ went out with the intro."""
    answers = []
    try:
        for i in range(len(C.JOIN_QUESTIONS)):
            if i:
                await channel.send(embed=join_question_embed(i))
            reply = await bot.wait_for("message", timeout=APP_ANSWER_SECS,
                                       check=lambda x: x.author.id == member.id and x.channel.id == channel.id)
            answers.append((reply.content or "").strip()[:1000] or "(no text)")
    except asyncio.TimeoutError:
        APP_ACTIVE.discard(member.id)
        try:
            await channel.send(embed=embed(C.JOIN_REQUEST_TITLE, C.JOIN_TIMEOUT, "Apply", AMBER))
        except discord.HTTPException:
            pass
        return None
    except discord.HTTPException:
        APP_ACTIVE.discard(member.id)
        return None
    finally:
        APP_TASKS.pop(member.id, None)
    APP_ACTIVE.discard(member.id)
    ok_ = await submit_application(guild, member, answers)
    try:
        await channel.send(embed=embed(C.JOIN_REQUEST_TITLE, C.JOIN_SENT if ok_ else
                                       "I couldn't send your request. Please contact an Executive.", "Apply"))
    except discord.HTTPException:
        pass
    return ok_


def application_embed(member, answers, status=None, color=None):
    e = embed(C.JOIN_REQUEST_TITLE, f"{member.mention} wants to join Mushin.", "Apply", color or C.BLUE)
    try:
        e.set_thumbnail(url=member.display_avatar.url)
    except AttributeError:
        pass
    e.add_field(name="Member", value=f"{member.mention} • {member}"[:1024], inline=True)
    created = getattr(member, "created_at", None)
    e.add_field(name="Account age", value=account_age(member)[0] if created else "Unknown", inline=True)
    for (n, q, _), a in zip(C.JOIN_QUESTIONS, answers):
        e.add_field(name=f"{n}. {q}"[:256], value=(a or "—")[:1024], inline=False)
    e.add_field(name="Status", value=status or "Pending • Quorum+ review", inline=False)
    return e


class ApplicationButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:app:(?P<act>approve|deny):(?P<uid>\d+)"):
    def __init__(self, act, uid, disabled=False):
        super().__init__(discord.ui.Button(label="Approve" if act == "approve" else "Deny",
                                           style=discord.ButtonStyle.success if act == "approve"
                                           else discord.ButtonStyle.danger, disabled=disabled,
                                           custom_id=f"mushin:app:{act}:{uid}"))
        self.act, self.uid = act, int(uid)

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["act"], match["uid"])

    async def callback(self, inter):
        await decide_application(inter, self.uid, self.act == "approve")


def application_view(uid, disabled=False):
    v = discord.ui.View(timeout=None)
    v.add_item(ApplicationButton("approve", uid, disabled))
    v.add_item(ApplicationButton("deny", uid, disabled))
    return v


def can_review(member):
    """Join requests: Quorum, Vice President, President, or the server owner."""
    return member.id == member.guild.owner_id or is_quorum_plus(member)


async def submit_application(guild, member, answers):
    """Post the request card in 聖・mary-geoise. One pending request per member."""
    await state_ready()
    if str(member.id) in STATE["apps"]:
        return True
    ch = chan(guild, "mary")
    if ch is None:
        print("apply: 聖・mary-geoise not found", flush=True)
        return False
    try:
        msg = await ch.send(embed=application_embed(member, answers), view=application_view(member.id),
                            allowed_mentions=NO_PINGS)
    except discord.HTTPException as ex:
        print(f"apply: couldn't post the request ({ex})", flush=True)
        return False
    STATE["apps"][str(member.id)] = {"msg": msg.id, "t": int(time.time())}
    save_state()
    await log(guild, "Join request", f"{member.mention} asked to join Mushin. Waiting for Quorum+ in {ch.mention}.")
    return True


async def announce_new_member(guild, member):
    """Approved: welcome them in 議・guild-hall (pings only the new member)."""
    ch = chan(guild, "hall")
    if ch is None:
        return None
    assoc = rank_role(guild, "Associate")
    e = embed(C.GUILD_WELCOME_TITLE, C.GUILD_WELCOME_TEXT.format(member=member.mention, associate=assoc.mention
                                                                  if assoc else "Associate"), "Apply")
    try:
        e.set_thumbnail(url=member.display_avatar.url)
    except AttributeError:
        pass
    try:
        return await ch.send(content=member.mention, embed=e,
                             allowed_mentions=discord.AllowedMentions(users=[member], roles=False, everyone=False))
    except discord.HTTPException as ex:
        print(f"apply: couldn't post the welcome ({ex})", flush=True)
        return None


async def decide_application(inter, uid, approve):
    g, u = inter.guild, inter.user
    if not can_review(u):
        return await inter.response.send_message("Only Quorum, Vice President, President or the server owner can "
                                                 "decide join requests.", ephemeral=True)
    async with APP_LOCK:
        msg = inter.message
        e = msg.embeds[0] if msg is not None and msg.embeds else None
        status = next((f for f in (e.fields if e else []) if f.name == "Status"), None)
        rec = STATE["apps"].get(str(uid))
        if (status is not None and not status.value.startswith("Pending")) or \
                (rec is not None and msg is not None and rec.get("msg") != msg.id):
            return await inter.response.send_message("This request was already decided.", ephemeral=True)
        await inter.response.defer()
        member = await get_member(g, uid)
        now = int(time.time())
        told = True
        if member is None:
            word, color, note = "Closed", GREY, f"Closed by {u.mention} • <t:{now}:R> • they left the server"
        elif approve:
            assoc, trav, power = rank_role(g, "Associate") or role(g, "Associate"), role(g, "Traveler"), \
                category_role(g, "power")
            try:
                give = [r for r in (assoc, power) if r is not None and r not in member.roles]
                if give:
                    await member.add_roles(*give, reason="Joined Mushin")
                if trav is not None and trav in member.roles:
                    await member.remove_roles(trav, reason="Joined Mushin")
            except discord.HTTPException as ex:
                return await inter.followup.send(f"I couldn't update their roles: {ex.text or ex}", ephemeral=True)
            await roblox_accept_join(member)  # no-op until the Mushin Roblox group exists
            await announce_new_member(g, member)
            told = await dm_embed(member, embed(C.JOIN_REQUEST_TITLE, C.JOIN_APPROVED, "Apply", C.GREEN))
            word, color, note = "Approved", C.GREEN, f"Approved by {u.mention} • <t:{now}:R>"
        else:
            told = await dm_embed(member, embed(C.JOIN_REQUEST_TITLE, C.JOIN_DENIED, "Apply", RED))
            word, color, note = "Denied", RED, f"Denied by {u.mention} • <t:{now}:R>"
        if member is not None and not told:
            note += " • result DM not delivered (their DMs are closed)"
        STATE["apps"].pop(str(uid), None)
        save_state()
        if e is not None:
            idx = next((i for i, f in enumerate(e.fields) if f.name == "Status"), None)
            if idx is None:
                e.add_field(name="Status", value=note, inline=False)
            else:
                e.set_field_at(idx, name="Status", value=note, inline=False)
            e.colour = color
            e.title = f"{C.JOIN_REQUEST_TITLE} • {word}"
        try:
            await inter.edit_original_response(embed=e, view=application_view(uid, disabled=True),
                                               allowed_mentions=NO_PINGS)
        except discord.HTTPException:
            pass
        audit(u.id, "join approve" if word == "Approved" else "join deny" if word == "Denied" else "join close", uid)
        await log(g, f"Join request {word.lower()}", f"<@{uid}> • {note}", color)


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
def information_section(guild, key):
    _, color, title, blocks = C.INFO[key]
    def tag(match):
        name = match.group(1)
        found = role(guild, name)
        return found.mention if found else "@" + name
    description = "\n\n━━━━━━━━━━━━━━━━━━━━━━━━\n\n".join(blocks)
    return embed(title, re.sub(r"\{([^}]+)\}", tag, description), "Information", color)


class InfoButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:info:(?P<key>\w+)"):
    def __init__(self, key):
        sec = C.INFO.get(key, (key, C.BLUE))
        super().__init__(discord.ui.Button(label=sec[0], style=discord.ButtonStyle.primary,
                                           custom_id=f"mushin:info:{key}"))
        self.key = key

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["key"])

    async def callback(self, inter):
        if self.key not in C.INFO:
            return await inter.response.send_message("That section no longer exists.", ephemeral=True)
        e = information_section(inter.guild, self.key)
        art = {"hall":"06-information.png","ranks":"07-ranks-and-hierarchy.png","alliances":"12-wave-alliance.png"}[self.key]
        await inter.response.send_message(embed=e, file=panel_banner(e, art), ephemeral=True, allowed_mentions=NO_PINGS)


# ───────────────────────── allies 友 / enemies 敵: the contract board (v1.3) ─────────────────────────
# Each panel keeps its banner and intro, lists its contracts by name, and carries one select menu: picking a
# contract opens its full card privately. Contracts live in the state message; every change is also written to
# 審・void-century as before, and the old v1.2 entry buttons keep answering on any message that still has them.
LISTS = {
    "allies": (C.ALLIES_TITLE, C.ALLIES_LIST, discord.ButtonStyle.primary, "Allies"),
    "enemies": (C.ENEMIES_TITLE, C.ENEMIES_LIST, discord.ButtonStyle.danger, "Enemies"),
}
BOARD_VERSION = "v1.5"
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
    # v1.5: no "press the button" line; the Contract Agreement button below the card is all that's needed
    e.add_field(name="Contract", value=f"{contract_emoji(c)} {contract_label(c)} • Active"
                + ("" if (c.get("contract") or "").strip() else "\nNo written contract yet."), inline=True)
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
@app_commands.command(name="contract", description="Create, modify or end an alliance, enemy or other contract")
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
@app_commands.command(name="bounty", description="Put a bounty on a player (adds them to the enemies list)")
@app_commands.describe(roblox_username="Their Roblox username (blank: the one they verified, if any)",
                       reward="The reward (anything)",
                       discord_user="Their Discord account, if they're in this server",
                       details="Why (optional)")
@rank_at_least("Trustee")
async def bounty(inter: discord.Interaction, roblox_username: str = "", reward: str = "",
                 discord_user: discord.User = None, details: str = ""):
    if not (reward or "").strip():
        return await inter.response.send_message("Give a reward.", ephemeral=True)
    roblox_username = roblox_username.strip() or linked_roblox(discord_user.id if discord_user else None)
    if not roblox_username:
        return await inter.response.send_message("Give their Roblox username (or pick a Discord user who verified "
                                                 "their Roblox account).", ephemeral=True)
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

    @discord.ui.button(label="Acknowledge", style=discord.ButtonStyle.danger, custom_id="mushin:order_ack")
    async def ack(self, inter, button):
        e = inter.message.embeds[0]
        field = next((f for f in e.fields if f.name.startswith("Acknowledged")), None)
        current = [] if (field is None or field.value == "—") else field.value.split(", ")
        if inter.user.mention in current:
            return await inter.response.send_message("You already acknowledged this.", ephemeral=True)
        current.append(inter.user.mention)
        e.clear_fields()
        e.add_field(name=f"Acknowledged ({len(current)})", value=", ".join(current)[:1024], inline=False)
        retain_banner_reference(inter.message, e)
        await inter.response.edit_message(embed=e)


def mission_embed(user, text):
    e = embed(MISSION_TITLE, f"{user.mention} has assigned Mushin a mission. Read the details, then press **Acknowledge**.\n\n**{text}**", "Missions", 0xDC143C)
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
@app_commands.command(name="mission", description="Assign a mission for Mushin to complete")
@app_commands.describe(mission="What Mushin needs to do (what, where, when)")
@rank_at_least("Trustee")
async def mission(inter: discord.Interaction, mission: str):
    c = chan(inter.guild, "missions")
    e = mission_embed(inter.user, mission)
    msg = await c.send(content="@here", embed=e, file=panel_banner(e, "10-missions.png"), view=MissionView(),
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
@app_commands.command(name="purge", description="Delete recent messages in this channel")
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
@app_commands.command(name="warn", description="Warn a member")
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
@app_commands.command(name="unwarn", description="Clear a member's warnings and AutoMod strikes")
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
@app_commands.command(name="timeout", description="Time out a member")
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
@app_commands.command(name="untimeout", description="Remove a member's timeout")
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
@app_commands.command(name="kick", description="Kick a member")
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
@app_commands.command(name="ban", description="Ban a member (Quorum)")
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
@app_commands.command(name="unban", description="Unban a user by ID (Quorum)")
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
@app_commands.command(name="slowmode", description="Set slowmode for a channel (0 turns it off)")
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
@app_commands.command(name="lock", description="Only Executive and above can talk in a channel")
@app_commands.describe(channel="Defaults to this channel")
@rank_at_least("Executive")
async def lock(inter: discord.Interaction, channel: discord.TextChannel = None):
    await set_lock(inter, channel, True)


@staff_gate("exec")
@app_commands.command(name="unlock", description="Let members send messages in a locked channel again")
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


# v1.5: /sticky is folded into a panel (no longer registered on its own)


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
                await sync_custom_role(guild, member_id, m)  # v1.5: boost ended and not Quorum+
        except asyncio.CancelledError:
            pass
    CAT_TASKS[member_id] = asyncio.get_running_loop().create_task(run())


@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    if after.guild.id != GUILD_ID or after.bot or before.roles == after.roles:
        return
    changed = set(before.roles) ^ set(after.roles)
    if any(is_rank(after.guild, r) or r.id in CATEGORY_IDS for r in changed) or \
            (str(after.id) in STATE["croles"] and is_booster(before) != is_booster(after)):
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
@app_commands.command(name="rank", description="Set a member's Mushin rank and its Authority category")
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
@app_commands.command(name="role", description="Give a member a server role, with a reason")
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
    elif r == booster_role(g):
        msg = f"{BOOSTER_ROLE} comes from boosting the server; Discord gives it."
    elif r in divider_section(g, DIVINE_DIVIDER) or r.id in {int(x) for x in STATE["croles"].values()}:
        msg = "Custom roles are personal; boosters make theirs in **/booster**."
    elif r.id in {d.get("role") for d in STATE["districts"].values()}:
        msg = "District roles go through **/district**."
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
SUPPORT_TITLES = {"sos": "Mushin's Backup Request", "asos": "Allied SOS • 救"}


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


async def acknowledge_backup(inter):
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
    retain_banner_reference(inter.message, e)
    await inter.response.edit_message(embed=e)


class SupportView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Acknowledge", style=discord.ButtonStyle.primary, custom_id="mushin:sos_ack")
    async def ack(self, inter, button):
        await acknowledge_backup(inter)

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


SUPPORT_COPY = ("**Backup**\nRequest help from Mushin members in Rell Seas. Include what’s happening and where responders can find you. "
                f"When you submit the form, the bot posts your request in <#{CH['support']}>.")


def eligible_for_backup(user):
    return top_rank(user) is not None


def support_panel():
    return embed("Mushin's Support • 救", SUPPORT_COPY, "Support")


class BackupModal(discord.ui.Modal, title="Mushin's Backup Request"):
    details = discord.ui.TextInput(label="Details", style=discord.TextStyle.paragraph, min_length=1, max_length=1500)
    server = discord.ui.TextInput(label="Server", required=False, max_length=200)
    roblox = discord.ui.TextInput(label="Roblox Username", required=False, max_length=60)

    async def on_submit(self, inter):
        if not eligible_for_backup(inter.user):
            return await inter.response.send_message(embed=support_panel(), ephemeral=True, allowed_mentions=NO_PINGS)
        await post_backup(inter, self.details.value, self.server.value, self.roblox.value)


class BackupEntry(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=900)
        self.user_id = user_id

    @discord.ui.button(label="Backup", style=discord.ButtonStyle.primary)
    async def open(self, inter, button):
        if inter.user.id != self.user_id or not eligible_for_backup(inter.user):
            return await inter.response.send_message(embed=support_panel(), ephemeral=True, allowed_mentions=NO_PINGS)
        await inter.response.send_modal(BackupModal())


@bot.tree.command(name="support", description="Open Mushin’s support and request backup")
async def support(inter: discord.Interaction):
    kw = {"view": BackupEntry(inter.user.id)} if eligible_for_backup(inter.user) else {}
    await inter.response.send_message(embed=support_panel(), ephemeral=True, allowed_mentions=NO_PINGS, **kw)


async def post_backup(inter, details, server, roblox_username):
    g, u = inter.guild, inter.user
    if not eligible_for_backup(u):
        return await inter.response.send_message(embed=support_panel(), ephemeral=True, allowed_mentions=NO_PINGS)
    wait = SUPPORT_COOLDOWN - (time.time() - SUPPORT_LAST.get(u.id, 0))
    if wait > 0:
        return await inter.response.send_message(f"You just called for support. Try again in {int(wait) + 1}s.", ephemeral=True)
    ch = chan(g, "support")
    if ch is None:
        return await inter.response.send_message("The support channel is unavailable.", ephemeral=True)
    e = support_embed("sos", u, details.strip(), server, roblox_username or linked_roblox(u.id))
    file = panel_banner(e, "11-buster-call.png")
    await inter.response.defer(ephemeral=True)
    bc = buster_role(g)
    try:
        await ch.send(content=bc.mention if bc else None, embed=e, view=BackupAlertView(), file=file,
                      allowed_mentions=discord.AllowedMentions(roles=[bc], users=False, everyone=False) if bc else NO_PINGS)
    except discord.HTTPException:
        return await inter.followup.send("I couldn’t post your backup request. Try again in a moment.", ephemeral=True)
    SUPPORT_LAST[u.id] = time.time()
    await inter.followup.send(embed=embed("Mushin's Support » Support Confirmation • 確",
                                        f"Help is on the way. Check {ch.mention}.", "Support"),
                                allowed_mentions=NO_PINGS, ephemeral=True)
    qlog(log_embed("Support call • sos", None, AMBER,
                   [("Caller", f"{u.mention} ({u})"), ("Channel", ch.mention), ("Details", details)]))


class BackupAlertView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Acknowledge", style=discord.ButtonStyle.primary, custom_id="mushin:backup_ack")
    async def ack(self, inter, button):
        await acknowledge_backup(inter)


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
    did, d = district_of(m)
    if d is not None:
        e.add_field(name="District", value=f"{d['name']} District" + (" • Shogun" if d.get("shogun") == m.id else ""),
                    inline=True)
    if is_booster(m):
        br = booster_role(guild)
        e.add_field(name="Booster", value=br.mention if br else BOOSTER_ROLE, inline=True)
    for label, div in (("Staff", STAFF_DIVIDER), ("Honors", HONORS_DIVIDER), ("Mastery", MASTERY_DIVIDER),
                       ("Titles", SPECIAL_DIVIDER), ("Custom Roles", CUSTOM_DIVIDER), ("Divine Role", DIVINE_DIVIDER)):
        rs = [r for r in divider_section(guild, div) if r in have and not (div == DIVINE_DIVIDER and r ==
                                                                            booster_role(guild))]
        if rs:
            e.add_field(name=label, value=" ".join(r.mention for r in rs)[:1024], inline=False)
    for label, k in INFO_SECTIONS:
        if k not in C.ROLE_CATS:
            continue
        rs = [r for r in category_roles(guild, k) if r in have]
        if rs:
            e.add_field(name=label, value=" ".join(r.mention for r in rs)[:1024], inline=True)
    return e


@app_commands.command(name="info", description="Show a member's Mushin card")
@app_commands.describe(member="Who (defaults to you)")
@rank_at_least("Traveler")
async def info_cmd(inter: discord.Interaction, member: discord.Member = None):
    m = member or inter.user
    await inter.response.send_message(embed=info_embed(inter.guild, m), ephemeral=True, allowed_mentions=NO_PINGS)


# ───────────────────────── /audit 査 ─────────────────────────
AUDIT_DIVIDER = "━━━━━━━━━━━━━━━━━━━━━━━━"


def audit_embed(guild, member, discord_entries=()):
    """v1.5: two sections with a divider between them. Actions Against: what was done to the member (warnings,
    AutoMod strikes, staff actions through the bot). Actions Made: what the member did (warnings given, actions
    through the bot, actions directly in Discord)."""
    uid = member.id
    received = STATE["mwarns"].get(str(uid), [])
    given = [(int(t), w) for t, ws in STATE["mwarns"].items() for w in ws if w.get("by") == uid]
    now = time.time()
    strikes = [t for t in STATE["warns"].get(str(uid), []) if now - t < 86400]
    actions = [a for a in STATE["audit"] if a.get("u") == uid]
    against = [a for a in STATE["audit"] if a.get("t") == uid and a.get("u") != uid and a.get("a") != "warn"]
    e = embed(f"Audit • {member.display_name}"[:256], None, "Moderation", AMBER, author="Mushin's Audit • 査")
    # ── Actions Against
    e.add_field(name="Actions Against • 受", value=f"{len(received)} warning(s) • {len(strikes)} AutoMod strike(s) "
                f"in 24h • {len(against)} staff action(s)", inline=False)
    lines = [f"**{i}.** {w['r'][:80]} • by <@{w['by']}> • <t:{w['t']}:R>" for i, w in enumerate(received, 1)]
    while lines and len("\n".join(lines)) > 1000:  # newest kept; Discord fields hold 1024
        lines.pop(0)
    e.add_field(name=f"Warnings received ({len(received)})", value="\n".join(lines) or "None", inline=False)
    e.add_field(name="AutoMod strikes (24h)", value=str(len(strikes)), inline=False)
    lines = [f"• **{a['a']}** by <@{a['u']}>" + (f" • {a['d'][:60]}" if a.get("d") else "") + f" • <t:{a['ts']}:R>"
             for a in against[-6:]]
    e.add_field(name=f"Staff actions on them ({len(against)})", value=("\n".join(lines) or "None")[:1024], inline=False)
    # ── divider
    e.add_field(name="\u200b", value=AUDIT_DIVIDER, inline=False)
    # ── Actions Made
    e.add_field(name="Actions Made • 為", value=f"{len(given)} warning(s) given • {len(actions)} through Transponder "
                f"Snail • {len(discord_entries)} directly in Discord", inline=False)
    lines = [f"• <@{t}>: {w['r'][:70]} • <t:{w['t']}:R>" for t, w in sorted(given, key=lambda x: x[1]["t"])[-5:]]
    e.add_field(name=f"Warnings given ({len(given)})", value="\n".join(lines) or "None", inline=False)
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
@app_commands.command(name="audit", description="A member's moderation and admin actions, and warnings given and received")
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
BOOST_GIVEAWAY_TITLE = "Mushin's Divine General's Giveaway • 賞"   # v1.5 revision 2: Divine General only giveaways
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
        if can_use(u, "event"):
            return True
        await open_panel(inter, "events")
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
@app_commands.command(name="event", description="Announce a guild event in 祭・events")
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
    # v1.5 revision 2: a Divine General only giveaway has its own title (same format) and the role's colour
    title = BOOST_GIVEAWAY_TITLE if g.get("boost") else GIVEAWAY_TITLE
    color = GREY if ended else (g.get("boost_color") or C.DIVINE) if g.get("boost") else C.BLUE
    e = embed(title + (" • Ended" if ended else ""), f"**{g['prize']}**" +
              (f"\n\n{g['details']}" if g.get("details") else ""), "Giveaways", color)
    e.add_field(name="Ends" if not ended else "Ended", value=f"<t:{g['end']}:F> (<t:{g['end']}:R>)", inline=True)
    e.add_field(name="Winners", value=str(g["w"]) if not ended else
                (", ".join(f"<@{w}>" for w in g.get("winners", [])) or "No valid entries"), inline=True)
    e.add_field(name="Host", value=f"<@{g['host']}>", inline=True)
    reqs = []
    br = f"<@&{g['boost_role']}>" if g.get("boost_role") else BOOSTER_ROLE
    if g.get("boost"):  # v1.5: Divine General only (no double entries here)
        reqs.append(f"{br} only")
    # revision 2: the 2 entries boosters get in normal giveaways aren't advertised; they're told when they enter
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
        if g.get("boost") and not is_booster(inter.user) and uid not in g["e"]:
            return await inter.response.send_message(f"This giveaway is for {BOOSTER_ROLE} only (server boosters).",
                                                     ephemeral=True)
        if uid in g["e"]:
            g["e"].remove(uid)
            note = "You left the giveaway."
        else:
            g["e"].append(uid)
            note = "You're entered. Good luck!"
            if not g.get("boost") and is_booster(inter.user):  # revision 2: told privately, never advertised
                note = f"You're entered with **2 entries** because you're a {BOOSTER_ROLE}. Good luck!"
        save_state()
        await inter.response.edit_message(embed=giveaway_embed(g))
        await inter.followup.send(note, ephemeral=True)


def giveaway_view(gid):
    v = discord.ui.View(timeout=None)
    v.add_item(GiveawayButton(gid))
    return v


def pick_winners(pool, k, rng=None):
    """Weighted draw without repeats: pool is {member id: entries}."""
    import random
    rng = rng or random
    pool = dict(pool)
    out = []
    while pool and len(out) < k:
        ids = list(pool)
        uid = rng.choices(ids, weights=[pool[i] for i in ids])[0]
        out.append(uid)
        pool.pop(uid)
    return out


async def draw_giveaway(gid, reroll=False):
    g = STATE["giveaways"].get(gid)
    guild = bot.get_guild(GUILD_ID)
    if g is None or guild is None:
        return None
    pool = {}  # member id -> entries
    for uid in g.get("e", []):
        m = guild.get_member(uid)
        if m is None or m.bot or (g.get("role") and not any(r.id == g["role"] for r in m.roles)):
            continue
        if reroll and uid in g.get("winners", []):
            continue
        booster = is_booster(m)
        if g.get("boost") and not booster:
            continue  # Divine General only: boost ended since they entered
        pool[uid] = 2 if booster and not g.get("boost") else 1  # v1.5: boosters get double entries in normal ones
    winners = pick_winners(pool, g["w"])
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
            try:
                await sweep_pvcs(now)  # v1.5: personal voice chats empty for 5 minutes
            except Exception as ex:
                print(f"voice: sweep error {type(ex).__name__}: {ex}", flush=True)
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
                       ping="Ping the Events & Gamenights role (default yes; pick False for no ping)",
                       booster_only="Divine General (server boosters) only")
@event_staff()
async def giveaway_start(inter: discord.Interaction, prize: str, winners: app_commands.Range[int, 1, 20],
                         duration: str, host: discord.Member = None, requirements: str = "",
                         required_role: discord.Role = None, details: str = "", ping: bool = True,
                         booster_only: bool = False):
    d = parse_duration(duration)
    if d is None or d > dt.timedelta(days=30) or d < dt.timedelta(minutes=1):
        return await inter.response.send_message("Use a duration from 1m to 30d, like 30m, 1h or 2d.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    await state_ready()
    ch = chan(inter.guild, "events")
    g = {"ch": ch.id, "prize": prize[:200], "w": int(winners), "end": int(time.time() + d.total_seconds()),
         "host": (host or inter.user).id, "req": requirements[:500], "details": details[:1000],
         "role": required_role.id if required_role and not required_role.is_default() else None, "e": [],
         "boost": bool(booster_only), "boost_role": getattr(booster_role(inter.guild), "id", None),
         "boost_color": divine_colour(inter.guild)}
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
                                                      ("Ends", f"<t:{g['end']}:F>"),
                                                      ("Entry", f"{BOOSTER_ROLE} only" if g["boost"] else
                                                       "Everyone"),
                                                      ("By", inter.user.mention)]))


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


# v1.5: /giveaway is folded into a panel (no longer registered on its own)


# ───────────────────────── /wiki 典 & /verify 証 (waiting) ─────────────────────────
WIKI_TYPES = ["Weapon", "Fighting Style", "Devil Fruit", "Haki", "Island", "Boss", "Item", "NPC", "Other"]


@app_commands.command(name="wiki", description="Look something up on the official Rell Seas wiki (coming soon)")
@app_commands.rename(wtype="type")
@app_commands.describe(wtype="What to look up", query="Name to search for")
@app_commands.choices(wtype=[app_commands.Choice(name=t, value=t) for t in WIKI_TYPES])
async def wiki(inter: discord.Interaction, wtype: app_commands.Choice[str], query: str = ""):
    e = embed("Mushin's Wiki • 典", "*Coming Soon*\n\nThe official Rell Seas wiki isn't live yet. Once it is, "
              f"**/wiki** will look up {wtype.name.lower()} info here.", "Wiki", C.GREEN)
    await inter.response.send_message(embed=e, ephemeral=True)


def linked_roblox(uid):
    """v1.5: the Roblox username linked with /verify, used whenever a command's Roblox username is left blank."""
    link = STATE["roblox"].get(str(uid)) if uid else None
    return (link or {}).get("name") or ""


def verify_embed():
    return embed("Mushin's Verification • 証",
                 "*Coming Soon*\n\nThe Mushin Roblox group isn't set up yet, so verification isn't open.\n\n"
                 "**Once it's live**\n\n• Verify your Roblox username in **/mushin** → **Verify**.\n\n"
                 "• Request to join the Mushin Roblox group.\n\n"
                 "• Press **Join Mushin** in 申・apply to request to join and answer the three questions I message you "
                 "by DM (turn on Direct Messages from server members first). Quorum+ review every request, and "
                 "you'll get the result by DM. Once approved, you begin as an Associate and I accept your Roblox "
                 "group request.\n\n"
                 "• Once verified, any command that asks for your Roblox username fills it in when you leave it "
                 "blank.", "Verification")


@app_commands.command(name="verify", description="Link your Roblox account (opens when the Mushin Roblox group is ready)")
@app_commands.describe(roblox_username="Your Roblox username (leave blank to see your link)")
async def verify(inter: discord.Interaction, roblox_username: str = ""):
    if not ROBLOX_GROUP_ID:
        return await inter.response.send_message(embed=verify_embed(), ephemeral=True)
    if not roblox_username.strip():
        name = linked_roblox(inter.user.id)
        return await inter.response.send_message(f"You're linked as **{name}**." if name else
                                                 "Type your Roblox username to link it.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    rb = await roblox_lookup(roblox_username.strip())
    if rb is None:
        return await inter.followup.send("I couldn't find that Roblox username. Check the spelling.", ephemeral=True)
    STATE["roblox"][str(inter.user.id)] = {"name": rb["name"], "id": rb["id"], "pending": True,
                                           "t": int(time.time())}
    save_state()
    await inter.followup.send(f"Linked **{rb['name']}**. Now request to join the Mushin Roblox group, then press "
                              f"**Join Mushin** in <#{CH['apply']}> to request to join: I'll message you three "
                              "questions by DM. Quorum+ review every request, and you'll get the result by DM. Once "
                              "approved, you begin as an Associate.", ephemeral=True)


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


@app_commands.command(name="mastery", description="Every occupation, its mastery role and how many members hold it")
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
    "perk": "{Divine General} or {Quorum}+", "dmanage": "District Shogun or {Quorum}+",
    "owner": "Server owner",
}
# v1.5: COMMAND_HELP is built from the panel actions (see "command panels" below), so it always matches them.


def req_label(guild, req):
    def sub(m):
        r = role(guild, m[1])
        return r.mention if r else "@" + m[1]
    return re.sub(r"\{([^}]+)\}", sub, REQ_LABELS[req])


def can_use(member, req):
    """Mirrors each command's own permission check."""
    g = member.guild
    if req == "owner":  # v1.5 revision 2: AutoMod settings are the server owner's alone (not every administrator)
        return member.id == g.owner_id
    if member.id == g.owner_id or member.guild_permissions.administrator or req == "all":
        return True
    current_rank = top_rank(member)
    at_least = lambda name: (lambda r: r is not None and current_rank is not None
                                      and current_rank.position >= r.position)(rank_role(g, name))
    if req == "traveler":
        traveler = role(g, "Traveler")
        return current_rank is not None or (traveler is not None and traveler in getattr(member, "roles", ()))
    if req == "member":
        return top_rank(member) is not None
    if req == "rep":
        rep = g.get_role(ALLY_REP_ROLE_ID) or role(g, ALLY_REP_ROLE)
        return rep is not None and rep in member.roles
    if req == "event":
        ec = role(g, "[-] Events Coordinator")
        return at_least("Trustee") or (ec is not None and ec in member.roles)
    if req == "perk":
        return perk_ok(member)
    if req == "dmanage":
        return is_quorumish(member) or shogun_of(member)[0] is not None
    return at_least({"trustee": "Trustee", "exec": "Executive", "quorum": "Quorum"}[req])


def command_lines(member):
    g = member.guild
    return [f"• {cmd} [{req_label(g, req)}]\n{desc}" for cmd, req, desc in COMMAND_HELP if can_use(member, req)]


def commands_messages(member):
    """Embeds for /commands, split under Discord's limits (4096 per embed, 6000 per message). Revision 3: ends with
    how to rank up (the same wording as the apply panel)."""
    embeds, cur = [], ""
    for line in command_lines(member) + [f"**{C.RANK_UP_TITLE}**\n{C.RANK_UP_TEXT}"]:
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


@app_commands.command(name="commands", description="Shows every command you can use")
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


# ───────────────────────── v1.5: booster perks 神 (Divine General and Quorum+) ─────────────────────────
def booster_role(guild):
    """The Server Booster role (renamed Divine General at deploy). Discord gives and removes it on boost."""
    r = getattr(guild, "premium_subscriber_role", None)
    return r if isinstance(r, discord.Role) else role(guild, BOOSTER_ROLE)


def divine_colour(guild):
    """Divine General's colour, read live (falls back to the colour read on Dec 13, 2026)."""
    r = booster_role(guild)
    v = getattr(getattr(r, "color", None), "value", 0) if r is not None else 0
    return v or C.DIVINE


def is_booster(member):
    if isinstance(getattr(member, "premium_since", None), dt.datetime):
        return True
    br = booster_role(member.guild)
    return br is not None and br in getattr(member, "roles", [])


def perk_ok(member):
    """Booster perks: Divine General (boosters), Quorum+ and the server owner."""
    return member.id == member.guild.owner_id or is_quorum_plus(member) or is_booster(member)


PERK_DENIED = f"Booster perks are for {BOOSTER_ROLE} (server boosters) and Quorum+."


async def keep_pvc_prefix(before, after):
    """Rev 4: a personal voice chat renamed in Discord (its owner can) keeps the 神・ prefix."""
    try:
        if before.name == after.name or str(after.id) not in STATE.get("pvc", {}) or after.name.startswith(PVC_PREFIX):
            return False
        await after.edit(name=pvc_name(after.name), reason="Personal voice chats keep the 神・ prefix")
        return True
    except (discord.HTTPException, AttributeError) as ex:
        print(f"voice: couldn't keep the prefix ({ex})", flush=True)
        return False


def pvc_of(uid):
    return next((int(cid) for cid, v in STATE["pvc"].items() if v.get("o") == uid), None)


def clean_name(text, cap):
    return re.sub(r"\s+", " ", (text or "").replace("━", "").strip())[:cap].strip()


def pvc_name(typed, member=None):
    """Rev 4: personal voice chats are named like the server's channels, 神・<the name the booster typed>. The prefix is
    added once (not doubled if they typed it); with no name, their display name is used."""
    rest = clean_name(typed, PVC_NAME_MAX)
    while rest.startswith(PVC_PREFIX):
        rest = rest[len(PVC_PREFIX):].strip()
    if not rest and member is not None:
        rest = clean_name(getattr(member, "display_name", None) or getattr(member, "name", ""), PVC_NAME_MAX)
    return PVC_PREFIX + ((rest or "voice")[:PVC_NAME_MAX - len(PVC_PREFIX)].strip() or "voice")


async def create_pvc(inter, name=None):
    g, u = inter.guild, inter.user
    if not perk_ok(u):
        return await inter.response.send_message(PERK_DENIED, ephemeral=True)
    await state_ready()
    name = pvc_name(name, u)
    cur = pvc_of(u.id)
    have = g.get_channel(cur) if cur else None
    if have is not None:
        return await inter.response.send_message(f"You already have {have.mention}. Close it in **/booster** first, "
                                                 "or it closes by itself after 5 minutes with nobody in it.",
                                                 ephemeral=True)
    if cur:
        STATE["pvc"].pop(str(cur), None)
    cat = g.get_channel(VOICE_CATEGORY_ID)  # revision 3: personal voice chats live in the Voice category
    ow = dict(cat.overwrites) if cat is not None else {}
    ow[u] = discord.PermissionOverwrite(view_channel=True, connect=True, speak=True, stream=True,
                                        use_voice_activation=True, priority_speaker=True, mute_members=True,
                                        deafen_members=True, move_members=True, manage_channels=True)
    await inter.response.defer(ephemeral=True)
    try:
        ch = await g.create_voice_channel(name, category=cat, overwrites=ow, reason=f"Personal voice chat for {u}")
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't create your voice chat: {ex.text or ex}", ephemeral=True)
    now = int(time.time())
    STATE["pvc"][str(ch.id)] = {"o": u.id, "t": now, "e": now}
    save_state()
    audit(u.id, "voice chat", None, name)
    await inter.followup.send(f"Created {ch.mention}. It's yours: you can mute, deafen and move people in it, and lock "
                              "or unlock it in **/booster**. It closes after 5 minutes with nobody in it.",
                              ephemeral=True, allowed_mentions=NO_PINGS)


async def my_pvc(inter):
    cid = pvc_of(inter.user.id)
    ch = inter.guild.get_channel(cid) if cid else None
    if ch is None:
        await inter.response.send_message("You don't have a personal voice chat right now. Create one in "
                                          "**/booster** first.", ephemeral=True)
    return ch


async def lock_pvc(inter, lock):
    ch = await my_pvc(inter)
    if ch is None:
        return
    g = inter.guild
    cat = g.get_channel(VOICE_CATEGORY_ID) or ch.category  # the access the voice chat was made with
    targets = [t for t in ch.overwrites if isinstance(t, discord.Role)]
    if g.default_role not in targets:
        targets.append(g.default_role)
    await inter.response.defer(ephemeral=True)
    try:
        for t in targets:
            ow = ch.overwrites_for(t)
            ow.connect = False if lock else (cat.overwrites_for(t).connect if cat is not None else None)
            await ch.set_permissions(t, overwrite=None if ow.is_empty() else ow,
                                     reason=f"Personal voice chat {'locked' if lock else 'unlocked'} by {inter.user}")
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't change your voice chat: {ex.text or ex}", ephemeral=True)
    STATE["pvc"].setdefault(str(ch.id), {"o": inter.user.id, "t": int(time.time()), "e": None})["lock"] = lock
    save_state()
    await inter.followup.send(f"{ch.mention} is {'locked: nobody new can join' if lock else 'unlocked'}.",
                              ephemeral=True, allowed_mentions=NO_PINGS)


async def close_pvc(inter):
    ch = await my_pvc(inter)
    if ch is None:
        return
    await inter.response.defer(ephemeral=True)
    try:
        await ch.delete(reason=f"Personal voice chat closed by {inter.user}")
    except discord.NotFound:
        pass
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't close it: {ex.text or ex}", ephemeral=True)
    STATE["pvc"].pop(str(ch.id), None)
    save_state()
    await inter.followup.send("Your voice chat is closed.", ephemeral=True)


def _people(ch):
    return [m for m in getattr(ch, "members", []) if not m.bot]


async def sweep_pvcs(now=None):
    """Every 15s: close personal voice chats that have been empty for 5 minutes. State-based, so restarts keep it."""
    now = now or time.time()
    guild = bot.get_guild(GUILD_ID)
    if guild is None:
        return []
    closed, changed = [], False
    for cid, v in list(STATE["pvc"].items()):
        ch = guild.get_channel(int(cid))
        if ch is None:
            STATE["pvc"].pop(cid, None)
            changed = True
            continue
        if _people(ch):
            if v.get("e") is not None:
                v["e"], changed = None, True
            continue
        if v.get("e") is None:
            v["e"], changed = int(now), True
            continue
        if now - v["e"] >= PVC_EMPTY_SECS:
            try:
                await ch.delete(reason="Personal voice chat: empty for 5 minutes")
            except discord.NotFound:
                pass
            except discord.HTTPException as ex:
                print(f"voice: couldn't close {cid} ({ex})", flush=True)
                continue
            STATE["pvc"].pop(cid, None)
            closed.append(cid)
            changed = True
    if changed:
        save_state()
    return closed


@bot.event
async def on_voice_state_update(member, before, after):
    if before.channel == after.channel:
        return
    changed = False
    for ch in (before.channel, after.channel):
        v = STATE["pvc"].get(str(ch.id)) if ch is not None else None
        if not v:
            continue
        e = None if _people(ch) else (v.get("e") or int(time.time()))
        if v.get("e") != e:
            v["e"], changed = e, True
    if changed:
        save_state()


COLOR_RE = re.compile(r"#?([0-9a-fA-F]{6})")


def parse_colour(text):
    m = COLOR_RE.fullmatch((text or "").strip())
    return int(m[1], 16) if m else None


def divine_divider(guild):
    return next((r for r in guild.roles if r.name.startswith("━") and DIVINE_DIVIDER in r.name), None)


def custom_role_of(guild, uid):
    rid = STATE["croles"].get(str(uid))
    return guild.get_role(int(rid)) if rid else None


async def set_custom_role(inter, name, colour_text):
    g, u = inter.guild, inter.user
    if not perk_ok(u):
        return await inter.response.send_message(PERK_DENIED, ephemeral=True)
    await state_ready()
    name = clean_name(name, CROLE_NAME_MAX)
    if not name or name.lstrip("@").lower() in ("everyone", "here"):
        return await inter.response.send_message("Pick a name for your role.", ephemeral=True)
    col = parse_colour(colour_text)
    if col is None:
        return await inter.response.send_message("Use a hex colour like #FF8800.", ephemeral=True)
    mine = custom_role_of(g, u.id)
    if any(r.name.casefold() == name.casefold() and r != mine for r in g.roles):
        return await inter.response.send_message("Another role already has that name. Pick a different one.",
                                                 ephemeral=True)
    await inter.response.defer(ephemeral=True)
    reason = f"Custom role for {u}"
    try:
        if mine is not None:
            await mine.edit(name=name, colour=discord.Colour(col), reason=reason)
            if mine not in u.roles:
                await u.add_roles(mine, reason=reason)
            verb = "Updated"
        else:
            div = divine_divider(g)
            if div is None:
                return await inter.followup.send("The Divine roles section isn't set up yet. Please tell a Quorum "
                                                 "member.", ephemeral=True)
            mine = await g.create_role(name=name, colour=discord.Colour(col), permissions=discord.Permissions.none(),
                                       hoist=False, mentionable=False, reason=reason)
            STATE["croles"][str(u.id)] = mine.id
            save_state()
            try:  # directly under the 神・Divine divider
                await mine.edit(position=max(div.position - 1, 1), reason=reason)
            except discord.HTTPException as ex:
                print(f"custom role: couldn't move {mine.id} ({ex})", flush=True)
            await u.add_roles(mine, reason=reason)
            verb = "Created"
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't set your role: {ex.text or ex}", ephemeral=True)
    audit(u.id, "custom role", None, f"{name} #{col:06X}")
    await inter.followup.send(f"{verb} your custom role {mine.mention} (#{col:06X}).", ephemeral=True,
                              allowed_mentions=NO_PINGS)


async def remove_custom_role(inter):
    mine = custom_role_of(inter.guild, inter.user.id)
    if mine is None:
        STATE["croles"].pop(str(inter.user.id), None)
        return await inter.response.send_message("You don't have a custom role.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    try:
        await mine.delete(reason=f"Custom role removed by {inter.user}")
    except discord.NotFound:
        pass
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't remove it: {ex.text or ex}", ephemeral=True)
    STATE["croles"].pop(str(inter.user.id), None)
    save_state()
    await inter.followup.send("Your custom role is removed.", ephemeral=True)


async def _find_member(guild, uid):
    """(member, gone): gone is True only when Discord says they aren't in the server (never on a network error)."""
    m = guild.get_member(int(uid))
    if m is not None:
        return m, False
    try:
        return await guild.fetch_member(int(uid)), False
    except discord.NotFound:
        return None, True
    except discord.HTTPException:
        return None, False


async def sync_custom_role(guild, uid, member=None, left=False):
    """A custom role stays while its owner boosts or is Quorum+; it's deleted when both end (or they leave).
    When the member can't be checked (cache empty, network error) nothing is deleted."""
    rid = STATE["croles"].get(str(uid))
    if not rid:
        return False
    m, gone = (None, True) if left else ((member, False) if member is not None else await _find_member(guild, uid))
    if m is None and not gone:
        return False
    if m is not None and perk_ok(m):
        return False
    r = guild.get_role(int(rid))
    try:
        if r is not None:
            await r.delete(reason="Custom role: boost ended" if m is not None else "Custom role: member left")
    except discord.NotFound:
        pass
    except discord.HTTPException as ex:
        print(f"custom role: couldn't delete {rid} ({ex})", flush=True)
        return False
    STATE["croles"].pop(str(uid), None)
    save_state()
    qlog(log_embed("Custom role removed • 神", None, GREY, [("Member", f"<@{uid}>"), ("Why", "Boost ended"
                   if m is not None else "Left the server")]))
    return True


async def reconcile_perks(guild):
    """Startup: drop custom roles whose owner no longer boosts (Quorum+ keep theirs) or left."""
    n = 0
    for uid in list(STATE["croles"]):
        if await sync_custom_role(guild, uid):
            n += 1
    if n:
        print(f"custom role: removed {n} custom role(s) after boosts ended", flush=True)
    return n


# ───────────────────────── v1.5: districts 区 ─────────────────────────
def is_quorumish(member):
    return member.id == member.guild.owner_id or is_quorum_plus(member)


def district_role(guild, d):
    return guild.get_role(int(d["role"])) if d.get("role") else None


def district_of(member):
    """(id, district) the member belongs to, or (None, None). One district per member."""
    ids = {r.id for r in getattr(member, "roles", [])}
    for did, d in STATE["districts"].items():
        if d.get("role") in ids or d.get("shogun") == member.id:
            return did, d
    return None, None


def find_district(name):
    n = (name or "").strip().casefold()
    return next(((k, d) for k, d in STATE["districts"].items() if d["name"].casefold() == n), (None, None))


def shogun_of(member):
    return next(((k, d) for k, d in STATE["districts"].items() if d.get("shogun") == member.id), (None, None))


def can_manage_district(member, d):
    return is_quorumish(member) or (d is not None and d.get("shogun") == member.id)


def district_members(guild, d):
    r = district_role(guild, d)
    return [m for m in guild.members if r is not None and r in m.roles and not m.bot]


def district_overwrites(guild, r, shogun, read_only):
    sov = guild.get_role(SOVEREIGN_ID)
    ow = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    ow[r] = discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=not read_only,
                                        add_reactions=True, connect=True, speak=True)
    if sov is not None:
        ow[sov] = discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=True)
    if shogun is not None:
        ow[shogun] = discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=True,
                                                 manage_messages=True)
    return ow


def district_name_from(text):
    name = clean_name(text, DISTRICT_NAME_MAX + 9)
    if name.lower().endswith(" district"):
        name = name[:-9].strip()
    return name[:DISTRICT_NAME_MAX].strip()


async def create_district(inter, name, shogun):
    g, u = inter.guild, inter.user
    if not is_quorumish(u):
        return await inter.response.send_message("Only Quorum+ can create districts.", ephemeral=True)
    await state_ready()
    name = district_name_from(name)
    if not name:
        return await inter.response.send_message("Give the district a name.", ephemeral=True)
    if find_district(name)[1] is not None or role(g, f"{name} District") is not None:
        return await inter.response.send_message(f"**{name} District** already exists.", ephemeral=True)
    if shogun is None or shogun.bot:
        return await inter.response.send_message("Pick a member (not a bot) as Shogun.", ephemeral=True)
    if district_of(shogun)[1] is not None:
        return await inter.response.send_message(f"{shogun.mention} is already in a district (one per member).",
                                                 ephemeral=True, allowed_mentions=NO_PINGS)
    await inter.response.defer(ephemeral=True)
    reason = f"District created by {u}"
    made = []
    try:
        r = await g.create_role(name=f"{name} District", permissions=discord.Permissions.none(), hoist=False,
                                mentionable=False, reason=reason)
        made.append(r)
        cat = await g.create_category(f"{name} District", overwrites=district_overwrites(g, r, shogun, False),
                                      reason=reason)
        made.append(cat)
        chans = {}
        for key, cname in DISTRICT_CHANNELS:
            ch = await g.create_text_channel(cname, category=cat, reason=reason,
                                             overwrites=district_overwrites(g, r, shogun, key in DISTRICT_READ_ONLY))
            made.append(ch)
            chans[key] = ch.id
        await shogun.add_roles(r, reason=f"Shogun of {name} District")
    except discord.HTTPException as ex:
        for obj in reversed(made):  # undo a half-made district
            try:
                await obj.delete(reason="District setup failed")
            except discord.HTTPException:
                pass
        return await inter.followup.send(f"Couldn't create the district: {ex.text or ex}", ephemeral=True)
    did = str(r.id)
    STATE["districts"][did] = {"name": name, "role": r.id, "cat": cat.id, "ch": chans, "shogun": shogun.id,
                               "t": int(time.time()), "by": u.id}
    save_state()
    audit(u.id, "district create", shogun.id, name)
    await log(g, f"District created • {name}", f"**By**: {u.mention}\n**Shogun**: {shogun.mention}\n"
              f"**Role**: {r.mention}\n**Category**: {cat.name}")
    await inter.followup.send(f"Created **{name} District** with {shogun.mention} as Shogun. Only its members, its "
                              "Shogun and The Sovereign can see it.", ephemeral=True, allowed_mentions=NO_PINGS)


async def _district_objs(guild, d):
    cat = guild.get_channel(int(d["cat"])) if d.get("cat") else None
    chans = [guild.get_channel(int(c)) for c in d.get("ch", {}).values()]
    return district_role(guild, d), cat, [c for c in chans if c is not None]


async def rename_district(inter, did, new):
    g, u = inter.guild, inter.user
    d = STATE["districts"].get(did)
    if d is None:
        return await inter.response.send_message("That district no longer exists.", ephemeral=True)
    if not can_manage_district(u, d):
        return await inter.response.send_message("Only this district's Shogun or Quorum+ can rename it.",
                                                 ephemeral=True)
    new = district_name_from(new)
    other = find_district(new)[0]
    if not new or (other is not None and other != did):
        return await inter.response.send_message("Pick a name no other district uses.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    r, cat, _ = await _district_objs(g, d)
    old = d["name"]
    try:
        if r is not None:
            await r.edit(name=f"{new} District", reason=f"District renamed by {u}")
        if cat is not None:
            await cat.edit(name=f"{new} District", reason=f"District renamed by {u}")
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't rename it: {ex.text or ex}", ephemeral=True)
    d["name"] = new
    save_state()
    audit(u.id, "district rename", None, f"{old} → {new}")
    await log(g, "District renamed", f"**{old} District** → **{new} District**\n**By**: {u.mention}")
    await inter.followup.send(f"Renamed to **{new} District**.", ephemeral=True)


async def set_district_shogun(inter, did, new):
    g, u = inter.guild, inter.user
    d = STATE["districts"].get(did)
    if d is None:
        return await inter.response.send_message("That district no longer exists.", ephemeral=True)
    if not is_quorumish(u):
        return await inter.response.send_message("Only Quorum+ can set a district's Shogun.", ephemeral=True)
    if new is None or new.bot:
        return await inter.response.send_message("Pick a member (not a bot) as Shogun.", ephemeral=True)
    other, _ = district_of(new)
    if other is not None and other != did:
        return await inter.response.send_message(f"{new.mention} is in another district (one per member).",
                                                 ephemeral=True, allowed_mentions=NO_PINGS)
    await inter.response.defer(ephemeral=True)
    r, cat, chans = await _district_objs(g, d)
    old = await get_member(g, d["shogun"]) if d.get("shogun") else None
    reason = f"District Shogun set by {u}"
    try:
        for obj in ([cat] if cat else []) + chans:
            if old is not None and old.id != new.id:
                await obj.set_permissions(old, overwrite=None, reason=reason)
            await obj.set_permissions(new, overwrite=discord.PermissionOverwrite(
                view_channel=True, read_message_history=True, send_messages=True, manage_messages=True), reason=reason)
        if r is not None and r not in new.roles:
            await new.add_roles(r, reason=reason)
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't change the Shogun: {ex.text or ex}", ephemeral=True)
    d["shogun"] = new.id
    save_state()
    audit(u.id, "district shogun", new.id, d["name"])
    await log(g, f"District Shogun • {d['name']}", f"**Shogun**: {new.mention}"
              + (f" (was {old.mention})" if old is not None and old.id != new.id else "") + f"\n**By**: {u.mention}")
    await inter.followup.send(f"{new.mention} is now Shogun of **{d['name']} District**.", ephemeral=True,
                              allowed_mentions=NO_PINGS)


async def district_member(inter, did, member, add):
    g, u = inter.guild, inter.user
    d = STATE["districts"].get(did)
    if d is None:
        return await inter.response.send_message("That district no longer exists.", ephemeral=True)
    if not can_manage_district(u, d):
        return await inter.response.send_message("Only this district's Shogun or Quorum+ can do that.",
                                                 ephemeral=True)
    r = district_role(g, d)
    if r is None or member is None:
        return await inter.response.send_message("I couldn't find that district's role or member.", ephemeral=True)
    if add:
        if member.bot or top_rank(member) is None:
            return await inter.response.send_message("Only Mushin members (Associate+) can join a district.",
                                                     ephemeral=True)
        other, od = district_of(member)
        if other is not None:
            return await inter.response.send_message(
                f"{member.mention} is already in **{od['name']} District** (one per member).", ephemeral=True,
                allowed_mentions=NO_PINGS)
    else:
        if member.id == d.get("shogun"):
            return await inter.response.send_message("That's the Shogun. Set a new Shogun first.", ephemeral=True)
        if r not in member.roles:
            return await inter.response.send_message(f"{member.mention} isn't in **{d['name']} District**.",
                                                     ephemeral=True, allowed_mentions=NO_PINGS)
    try:
        if add:
            await member.add_roles(r, reason=f"Added to {d['name']} District by {u}")
        else:
            await member.remove_roles(r, reason=f"Removed from {d['name']} District by {u}")
    except discord.HTTPException as ex:
        return await inter.response.send_message(f"Couldn't change their roles: {ex.text or ex}", ephemeral=True)
    audit(u.id, "district add" if add else "district remove", member.id, d["name"])
    await inter.response.send_message(f"{'Added' if add else 'Removed'} {member.mention} "
                                      f"{'to' if add else 'from'} **{d['name']} District**.", ephemeral=True,
                                      allowed_mentions=NO_PINGS)


def district_embed(guild, d):
    r = district_role(guild, d)
    ms = district_members(guild, d)
    e = embed(f"{d['name']} District", None, "Districts", author="Mushin's Districts • 区")
    e.add_field(name="Shogun", value=f"<@{d['shogun']}>" if d.get("shogun") else "None (Quorum+ set one)",
                inline=True)
    e.add_field(name="Members", value=str(len(ms)), inline=True)
    e.add_field(name="Role", value=r.mention if r else "—", inline=True)
    if d.get("t"):
        e.add_field(name="Founded", value=f"<t:{int(d['t'])}:D>", inline=True)
    e.add_field(name="Channels", value=" ".join(f"<#{c}>" for c in d.get("ch", {}).values()) or "—", inline=False)
    if ms:
        e.add_field(name="Roster", value=" ".join(m.mention for m in ms[:40])[:1024], inline=False)
    return e


def districts_list_embed(guild):
    lines = []
    for d in sorted(STATE["districts"].values(), key=lambda d: d["name"].lower()):
        lines.append(f"• **{d['name']} District** • Shogun "
                     + (f"<@{d['shogun']}>" if d.get("shogun") else "none") + f" • {len(district_members(guild, d))} "
                     "member(s)")
    return embed("Mushin's Districts • 区", "\n\n".join(lines) or "No districts yet.", "Districts")


async def disband_district(inter, did):
    g, u = inter.guild, inter.user
    d = STATE["districts"].get(did)
    if d is None:
        return await inter.response.send_message("That district no longer exists.", ephemeral=True)
    if not is_quorumish(u):
        return await inter.response.send_message("Only Quorum+ can disband a district.", ephemeral=True)
    await inter.response.defer(ephemeral=True)
    r, cat, chans = await _district_objs(g, d)
    reason = f"District disbanded by {u}"
    for obj in chans + [x for x in (cat, r) if x is not None]:
        try:
            await obj.delete(reason=reason)
        except discord.NotFound:
            pass
        except discord.HTTPException as ex:
            return await inter.followup.send(f"Couldn't finish disbanding: {ex.text or ex}. Try again.",
                                             ephemeral=True)
    STATE["districts"].pop(did, None)
    save_state()
    audit(u.id, "district disband", None, d["name"])
    await log(g, f"District disbanded • {d['name']}", f"**By**: {u.mention}", RED)
    await inter.followup.send(f"**{d['name']} District** is disbanded (channels, category and role removed).",
                              ephemeral=True)


async def district_member_left(guild, uid):
    for d in STATE["districts"].values():
        if d.get("shogun") == uid:
            d["shogun"] = None
            save_state()
            qlog(log_embed(f"District needs a Shogun • {d['name']}", f"<@{uid}> left the server. Quorum+, set a new "
                           "Shogun in **/district**.", AMBER))


# ───────────────────────── v1.5: command panels 令 ─────────────────────────
# Every staff and member command lives in one of six panels. Each panel is private, shows only the actions the caller
# may use, and each action opens a form (or acts right away). Every action re-checks its own permission when it runs.
class Field:
    def __init__(self, key, kind, label, desc=None, required=True, max_length=None, placeholder=None, default=None,
                 choices=None, max_values=1):
        self.key, self.kind, self.label, self.desc, self.required = key, kind, label, desc, required
        self.max_length, self.placeholder, self.default, self.choices = max_length, placeholder, default, choices
        self.max_values = max_values


class Act:
    def __init__(self, key, group, label, req, desc, run, fields=(), style=discord.ButtonStyle.primary,
                 pick=None, title=None):
        self.key, self.group, self.label, self.req, self.desc, self.run = key, group, label, req, desc, run
        self.fields, self.style, self.pick, self.title = list(fields), style, pick, title or label


def act_allowed(member, act):
    if act.group == "admin" and act.req != "owner":
        if member.id == member.guild.owner_id:
            return True
        administrator = role(member.guild, "[+] Mushin Administrator")
        moderator = role(member.guild, "[+] Mushin Moderator")
        roles = getattr(member, "roles", ())
        if administrator is not None and administrator in roles:
            return True
        sensitive = {"ban", "unban", "purge", "sticky_set", "sticky_remove"}
        return moderator is not None and moderator in roles and act.key not in sensitive
    return can_use(member, act.req)


def _component(f, inter, ctx):
    default = f.default(inter, ctx) if callable(f.default) else f.default
    if f.kind in ("text", "long"):
        return discord.ui.TextInput(style=discord.TextStyle.paragraph if f.kind == "long" else discord.TextStyle.short,
                                    required=f.required, max_length=f.max_length, placeholder=f.placeholder,
                                    default=(default or None))
    if f.kind == "user":
        kw = {"default_values": default} if default else {}
        return discord.ui.UserSelect(min_values=1 if f.required else 0, max_values=f.max_values,
                                     required=f.required, placeholder=f.placeholder, **kw)
    if f.kind in {"channel", "district_channel"}:
        channel_types = [discord.ChannelType.text] if f.kind == "channel" else [discord.ChannelType.text, discord.ChannelType.voice]
        return discord.ui.ChannelSelect(channel_types=channel_types, min_values=1 if f.required else 0,
                                        max_values=1, required=f.required, placeholder=f.placeholder)
    if f.kind == "role":
        return discord.ui.RoleSelect(min_values=1 if f.required else 0, max_values=1, required=f.required,
                                     placeholder=f.placeholder)
    opts = [discord.SelectOption(label=str(lbl)[:100], value=str(val)[:100], default=str(val) == str(default))
            for lbl, val in f.choices]
    return discord.ui.Select(options=opts, min_values=1 if f.required else 0, max_values=1, required=f.required,
                             placeholder=f.placeholder)


class ActionModal(discord.ui.Modal):
    def __init__(self, act, ctx=None, inter=None):
        super().__init__(title=act.title[:45], timeout=900)
        self.act, self.ctx = act, ctx or {}
        self.inputs = {}
        for f in act.fields:
            comp = _component(f, inter, self.ctx)
            self.inputs[f.key] = (f, comp)
            self.add_item(discord.ui.Label(text=f.label[:45], description=(f.desc or None) and f.desc[:100],
                                           component=comp))

    def collect(self):
        vals = {}
        for key, (f, c) in self.inputs.items():
            if f.kind in ("text", "long"):
                vals[key] = (c.value or "").strip()
            else:
                vs = list(c.values)
                vals[key] = vs if f.max_values > 1 else (vs[0] if vs else None)
        return vals

    async def on_submit(self, inter: discord.Interaction):
        if not act_allowed(inter.user, self.act):
            return await inter.response.send_message("You can't use this.", ephemeral=True)
        vals = await resolve_values(inter, self.collect())
        await self.act.run(inter, vals, self.ctx)


async def resolve_values(inter, vals):
    """Users picked in a form become Members when they're in the server; channels become real channels."""
    g = inter.guild

    async def one(v):
        if isinstance(v, (discord.User, discord.Member)) or type(v).__name__ in ("User", "Member"):
            if not isinstance(v, discord.Member):
                return await get_member(g, v.id) or v
            return v
        if isinstance(v, app_commands.AppCommandChannel):
            return g.get_channel(v.id) or v
        return v
    out = {}
    for k, v in vals.items():
        out[k] = [await one(x) for x in v] if isinstance(v, list) else await one(v)
    return out


def _int(text, lo, hi):
    try:
        n = int((text or "").strip())
    except ValueError:
        return None
    return n if lo <= n <= hi else None


async def say(inter, text):
    if inter.response.is_done():
        return await inter.followup.send(text, ephemeral=True, allowed_mentions=NO_PINGS)
    return await inter.response.send_message(text, ephemeral=True, allowed_mentions=NO_PINGS)


def ch_of(v, inter):
    return v if v is not None else inter.channel


async def _need_member(inter, m):
    if not isinstance(m, discord.Member):
        await say(inter, "That user isn't in this server.")
        return None
    return m


# ── /admin actions (each keeps its v1.4 permission)
async def run_warn(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await warn.callback(inter, m, v["reason"])


async def run_unwarn(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await unwarn.callback(inter, m)


async def run_timeout(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await timeout_cmd.callback(inter, m, v["duration"], v["reason"])


async def run_untimeout(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await untimeout.callback(inter, m)


async def run_kick(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await kick.callback(inter, m, v["reason"])


async def run_ban(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await ban.callback(inter, m, v["reason"], _int(v.get("days") or "0", 0, 7) or 0)


async def run_unban(inter, v, ctx):
    await unban.callback(inter, v["user_id"])


async def run_purge(inter, v, ctx):
    n = _int(v["amount"], 1, 100)
    if n is None:
        return await say(inter, "Amount must be a number from 1 to 100.")
    m = v.get("member")
    if m is not None and not isinstance(m, discord.Member):
        return await say(inter, "That user isn't in this server.")
    await purge.callback(inter, n, m)


async def run_slowmode(inter, v, ctx):
    n = _int(v["seconds"], 0, 21600)
    if n is None:
        return await say(inter, "Seconds must be a number from 0 to 21600.")
    await slowmode.callback(inter, n, v.get("channel"))


async def run_lock(inter, v, ctx):
    await set_lock(inter, v.get("channel"), True)


async def run_unlock(inter, v, ctx):
    await set_lock(inter, v.get("channel"), False)


async def run_sticky_set(inter, v, ctx):
    await sticky_set.callback(inter, v["message"])


async def run_sticky_remove(inter, v, ctx):
    await sticky_remove.callback(inter)


async def run_audit(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await audit_cmd.callback(inter, m)


# ── /guild actions
async def run_rank(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await rank_cmd.callback(inter, m, app_commands.Choice(name=v["rank"], value=v["rank"]))


async def run_role(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await role_cmd.callback(inter, m, v["role"], v["reason"])


async def run_mission(inter, v, ctx):
    await mission.callback(inter, v["mission"])


async def run_bounty(inter, v, ctx):
    await bounty.callback(inter, reward=v["reward"], roblox_username=v.get("roblox") or "",
                          discord_user=v.get("discord_user"), details=v.get("details") or "")


# ── /mushin actions
async def run_info_me(inter, v, ctx):
    await info_cmd.callback(inter, None)


async def run_info_member(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await info_cmd.callback(inter, m)


async def run_mastery(inter, v, ctx):
    await mastery_cmd.callback(inter)


async def run_commands(inter, v, ctx):
    await commands_cmd.callback(inter)


async def run_wiki(inter, v, ctx):
    await wiki.callback(inter, app_commands.Choice(name=v["type"], value=v["type"]), v.get("query") or "")


async def run_verify(inter, v, ctx):
    await verify.callback(inter, v.get("roblox") or "")


# ── /booster actions
async def run_vc_create(inter, v, ctx):
    await create_pvc(inter, v.get("name"))


async def run_vc_lock(inter, v, ctx):
    if not perk_ok(inter.user):
        return await say(inter, PERK_DENIED)
    await lock_pvc(inter, True)


async def run_vc_unlock(inter, v, ctx):
    if not perk_ok(inter.user):
        return await say(inter, PERK_DENIED)
    await lock_pvc(inter, False)


async def run_vc_close(inter, v, ctx):
    await close_pvc(inter)


async def run_crole(inter, v, ctx):
    await set_custom_role(inter, v["name"], v["colour"])


async def run_crole_remove(inter, v, ctx):
    await remove_custom_role(inter)


def _crole_default(attr):
    def f(inter, ctx):
        r = custom_role_of(inter.guild, inter.user.id) if inter is not None else None
        if r is None:
            return None
        return r.name if attr == "name" else f"#{r.color.value:06X}"
    return f


def _linked_default(inter, ctx):
    return linked_roblox(inter.user.id) if inter is not None else None


# ── /district actions
async def run_district_create(inter, v, ctx):
    m = await _need_member(inter, v["shogun"])
    if m:
        await create_district(inter, v["name"], m)


async def run_district_rename(inter, v, ctx):
    await rename_district(inter, ctx["did"], v["name"])


async def run_district_shogun(inter, v, ctx):
    m = await _need_member(inter, v["shogun"])
    if m:
        await set_district_shogun(inter, ctx["did"], m)


async def run_district_add(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await district_member(inter, ctx["did"], m, True)


async def run_district_remove(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await district_member(inter, ctx["did"], m, False)


DISTRICT_EXTENSIONS_LOCK = asyncio.Lock()
DISTRICT_EXTRA_RANKS = 5
DISTRICT_CHANNEL_LIMIT = 10


def tracked_district_ranks(d):
    return d.get("ranks", [])


def promoted_rank(ranks, role_ids, step):
    """The list is ordered from lowest to highest; None means district member with no added rank."""
    level = max((i for i, rank in enumerate(ranks) if rank["id"] in role_ids), default=-1)
    target = level + step
    return target if -1 <= target < len(ranks) else None


async def run_district_extension(inter, v, ctx):
    """All mutations are scoped to this district's tracked objects and recheck the caller at submit."""
    async with DISTRICT_EXTENSIONS_LOCK:
        d = STATE["districts"].get(ctx.get("did"))
        g, u = inter.guild, inter.user
        if d is None or not can_manage_district(u, d):
            return await say(inter, "Only the district's Shogun or Quorum+ can manage it.")
        membership, category, _ = await _district_objs(g, d)
        mode = ctx["extension"]
        ranks = tracked_district_ranks(d)
        label = clean_name(v.get("name", ""), 45)
        reason = f"District {mode.replace('_', ' ')} by {u}"
        if mode in {"remove_rank", "remove_channel"} and v.get("confirm") != "DELETE":
            return await say(inter, "No changes made. Type DELETE to confirm removal.")
        try:
            if mode == "add_rank":
                if not label or len(ranks) >= DISTRICT_EXTRA_RANKS or any(r["name"].casefold() == label.casefold()
                                                                        for r in ranks):
                    return await say(inter, "Use a new name and keep at most five custom ranks per district.")
                rank = await g.create_role(name=f"{d['name']} District • {label}"[:100],
                                           permissions=discord.Permissions.none(), mentionable=False,
                                           reason=reason)
                d["ranks"] = ranks + [{"name": label, "id": rank.id}]
            elif mode == "remove_rank":
                found = next((r for r in ranks if r["name"].casefold() == label.casefold()), None)
                if found is None:
                    return await say(inter, "That is not a rank created for this district.")
                rank = g.get_role(found["id"])
                if rank is not None:
                    await rank.delete(reason=reason)
                d["ranks"] = [r for r in ranks if r["id"] != found["id"]]
            elif mode in {"promote", "demote"}:
                member = await _need_member(inter, v.get("member"))
                if member is None:
                    return
                if membership is None or membership not in member.roles or member.id == d.get("shogun"):
                    return await say(inter, "Pick a member of this district other than its Shogun.")
                ids = {r.id for r in member.roles}
                level = promoted_rank(ranks, ids, 1 if mode == "promote" else -1)
                if level is None:
                    return await say(inter, "There is no next rank in that direction.")
                track_ids = {r["id"] for r in ranks}
                roles = [r for r in member.roles if not r.is_default() and r.id not in track_ids]
                if level >= 0:
                    next_role = g.get_role(ranks[level]["id"])
                    if next_role is None:
                        return await say(inter, "The next role is missing. Ask staff to check the district.")
                    roles.append(next_role)
                # A single role-list update, preserving every role unrelated to this district.
                await member.edit(roles=roles, reason=reason)
            elif mode == "add_channel":
                if category is None or not label or len(d.get("ch", {})) >= DISTRICT_CHANNEL_LIMIT:
                    return await say(inter, "A named channel and an existing category are required (ten channels max).")
                if any(ch.name.casefold() == label.casefold() for ch in category.channels):
                    return await say(inter, "This district already has a channel with that name.")
                create = g.create_voice_channel if v.get("type") == "voice" else g.create_text_channel
                ch = await create(label, category=category, reason=reason)
                d.setdefault("ch", {})[f"extra:{ch.id}"] = ch.id
            elif mode == "remove_channel":
                ch = v.get("channel")
                if ch is None or category is None or ch.category_id != category.id:
                    return await say(inter, "Pick a channel belonging to this district.")
                key = next((k for k, cid in d.get("ch", {}).items()
                            if k.startswith("extra:") and cid == ch.id), None)
                if key is None:
                    return await say(inter, "Only extra channels created by District Management can be removed here.")
                await ch.delete(reason=reason)
                d["ch"].pop(key)
            else:
                return await say(inter, "Unknown action. No changes made.")
        except discord.HTTPException:
            return await say(inter, "Discord did not confirm the change. Check the district before trying again.")
        save_state()
        audit(u.id, f"district {mode}", None, d["name"])
        return await say(inter, f"Done in {d['name']} District.")


def district_extension(mode):
    async def run(inter, values, ctx):
        await run_district_extension(inter, values, {**ctx, "extension": mode})
    return run


async def run_district_info(inter, v, ctx):
    d = STATE["districts"].get(ctx.get("did"))
    if d is None:
        return await say(inter, "That district no longer exists.")
    await inter.response.send_message(embed=district_embed(inter.guild, d), ephemeral=True, allowed_mentions=NO_PINGS)


async def run_district_list(inter, v, ctx):
    await inter.response.send_message(embed=districts_list_embed(inter.guild), ephemeral=True,
                                      allowed_mentions=NO_PINGS)


# ── pickers: a step before the form (choose a district, a contract, a giveaway, event/giveaway options)
class PickView(discord.ui.View):
    def __init__(self, owner_id, timeout=600):
        super().__init__(timeout=timeout)
        self.owner_id = owner_id

    async def interaction_check(self, inter):
        return inter.user.id == self.owner_id


async def continue_act(inter, act, ctx):
    """After a picker: open the action's form, or run it when it has no fields."""
    if not act_allowed(inter.user, act):
        return await say(inter, "You can't use this.")
    if act.fields:
        return await inter.response.send_modal(ActionModal(act, ctx, inter))
    await act.run(inter, {}, ctx)


def districts_for(member, act):
    """Districts this member may act on with this action."""
    if is_quorumish(member) or act.key == "district_info":  # anyone in Mushin can look up any district
        return [(k, d) for k, d in sorted(STATE["districts"].items(), key=lambda x: x[1]["name"].lower())]
    k, d = shogun_of(member)
    return [(k, d)] if k else []


async def pick_district(inter, act):
    ds = districts_for(inter.user, act)
    if not ds:
        return await say(inter, "There are no districts you can manage yet." if act.key != "district_info"
                         else "There are no districts yet.")
    if len(ds) == 1:
        return await continue_act(inter, act, {"did": ds[0][0]})
    view = PickView(inter.user.id)
    sel = discord.ui.Select(placeholder="Pick a district", options=[
        discord.SelectOption(label=f"{d['name']} District"[:100], value=k) for k, d in ds[:25]])

    async def chosen(i):
        await continue_act(i, act, {"did": sel.values[0]})
    sel.callback = chosen
    view.add_item(sel)
    await inter.response.send_message(f"**{act.title}** • pick a district.", view=view, ephemeral=True)


async def run_district_disband(inter, v, ctx):
    """Disband asks once more before removing anything."""
    d = STATE["districts"].get(ctx.get("did"))
    if d is None:
        return await say(inter, "That district no longer exists.")
    view = PickView(inter.user.id)
    btn = discord.ui.Button(label=f"Disband {d['name']} District"[:80], style=discord.ButtonStyle.danger)

    async def confirm(j):
        await disband_district(j, ctx["did"])
    btn.callback = confirm
    view.add_item(btn)
    await inter.response.send_message(f"Disbanding removes **{d['name']} District**'s channels, category and role. "
                                      "This can't be undone.", view=view, ephemeral=True)


# contracts: create (type → form) or pick an existing one (modify form / terminate)
class ContractFormModal(discord.ui.Modal):
    def __init__(self, t, existing=None):
        verb = "Edit" if existing else "New"
        super().__init__(title=(f"{verb} {CONTRACT_TYPES[t][1]}" + (f" • {existing['name']}" if existing else ""))[:45],
                         timeout=900)
        self.t, self.existing = t, existing
        ex = existing or {}
        self.org = None
        if existing is None:
            self.org = discord.ui.TextInput(max_length=100, placeholder="Organization or player")
            self.add_item(discord.ui.Label(text="Organization", component=self.org))
        self.links = discord.ui.TextInput(required=False, max_length=1000, default=(ex.get("links") or None),
                                          placeholder="Server invite, group, proof")
        self.add_item(discord.ui.Label(text="Links", description="Optional. Empty it to clear.", component=self.links))
        self.reps = None
        if t != "enemy":
            ids = [int(x) for x in re.findall(r"<@!?(\d+)>", ex.get("reps") or "")][:10]
            kw = {"default_values": [discord.Object(id=i, type=discord.User) for i in ids]} if ids else {}
            self.reps = discord.ui.UserSelect(min_values=0, max_values=10, required=False, **kw)
            self.add_item(discord.ui.Label(text="Representatives", description="Their representative(s). They get "
                                           "Allied Representative on alliances.", component=self.reps))
        self.details = discord.ui.TextInput(style=discord.TextStyle.paragraph, required=False, max_length=DETAILS_MAX,
                                            default=(ex.get("details") or "")[:DETAILS_MAX] or None,
                                            placeholder="Who the organization or player is")
        self.add_item(discord.ui.Label(text="Details", description="Who they are. Shown at the top of their card.",
                                       component=self.details))
        self.contract = discord.ui.TextInput(style=discord.TextStyle.paragraph, required=False, max_length=CONTRACT_MAX,
                                             default=(ex.get("contract") or "")[:CONTRACT_MAX] or None,
                                             placeholder="The signed contract: the rules both sides agreed to.")
        self.add_item(discord.ui.Label(text="Contract", description="The signed contract text. Everyone can read it "
                                       "on the board.", component=self.contract))

    async def on_submit(self, inter):
        if not can_use(inter.user, "quorum"):
            return await inter.response.send_message("You need Quorum or higher for this.", ephemeral=True)
        links = (self.links.value or "").strip()
        reps = None
        if self.reps is not None:
            reps = " ".join(f"<@{u.id}>" for u in self.reps.values)
        if self.existing is None:
            name = (self.org.value or "").strip()[:100]
            if not name:
                return await inter.response.send_message("Give the organization's name.", ephemeral=True)
            return await apply_contract(inter, self.t, "create", name, self.details.value or "",
                                        self.contract.value or "", links, reps or "")
        await apply_contract(inter, self.t, "modify", self.existing["name"], self.details.value or "",
                             self.contract.value or "", links or "none", (reps or "none") if reps is not None else "")


async def pick_contract(inter, act):
    view = PickView(inter.user.id)
    new = discord.ui.Select(placeholder="Create a new contract", options=[
        discord.SelectOption(label="New alliance", value="ally", emoji="🤝"),
        discord.SelectOption(label="New enemy (Kill on Sight)", value="enemy", emoji="⚔️"),
        discord.SelectOption(label="New other agreement", value="misc", emoji="📜")])

    async def create(i):
        if not can_use(i.user, "quorum"):
            return await say(i, "You need Quorum or higher for this.")
        await i.response.send_modal(ContractFormModal(new.values[0]))
    new.callback = create
    view.add_item(new)
    cs = sorted(STATE["contracts"].values(), key=lambda c: c.get("name", "").lower())
    if cs:
        old = discord.ui.Select(placeholder="Modify or terminate a contract", options=[
            discord.SelectOption(label=f"{c['name']} ({contract_label(c)})"[:100], value=c["id"],
                                 emoji=contract_emoji(c)) for c in cs[:25]])

        async def chosen(i):
            c = STATE["contracts"].get(old.values[0])
            if c is None:
                return await say(i, "That contract has ended or was changed.")
            v2 = PickView(i.user.id)
            mb = discord.ui.Button(label="Modify", style=discord.ButtonStyle.primary)
            tb = discord.ui.Button(label="Terminate", style=discord.ButtonStyle.danger)

            async def modify(j):
                if not can_use(j.user, "quorum"):
                    return await say(j, "You need Quorum or higher for this.")
                await j.response.send_modal(ContractFormModal(c["type"], c))

            async def terminate(j):
                if not can_use(j.user, "quorum"):
                    return await say(j, "You need Quorum or higher for this.")
                await j.response.defer(ephemeral=True)
                await apply_contract(j, c["type"], "terminate", c["name"])
            mb.callback, tb.callback = modify, terminate
            v2.add_item(mb)
            v2.add_item(tb)
            await i.response.send_message(embed=contract_card(c), view=v2, ephemeral=True, allowed_mentions=NO_PINGS)
        old.callback = chosen
        view.add_item(old)
    await inter.response.send_message("**Contract** • create a new one, or pick one to modify or terminate"
                                      + (" (the 25 first by name are listed)." if len(cs) > 25 else "."),
                                      view=view, ephemeral=True)


# events and giveaways: options first (menus), then the form
def _opt_select(placeholder, options, default=None):
    return discord.ui.Select(placeholder=placeholder, options=[
        discord.SelectOption(label=lbl[:100], value=val[:100], default=(val == default)) for lbl, val in options])


class EventSetupView(PickView):
    def __init__(self, owner_id):
        super().__init__(owner_id)
        self.vals = {"type": None, "tz": CENTRAL, "host": None, "ping": "yes"}
        self.etype = _opt_select("Event type", [(t, t) for t in EVENT_TYPES])
        self.tz = _opt_select("Time zone (default Central)", [(k, v) for k, v in TZ_CHOICES.items()], CENTRAL)
        self.host = discord.ui.UserSelect(placeholder="Host (default: you)", min_values=0, max_values=1)
        self.ping = _opt_select("Ping Events & Gamenights?", [("Ping the event role", "yes"), ("No ping", "no")], "yes")
        for key, item in (("type", self.etype), ("tz", self.tz), ("host", self.host), ("ping", self.ping)):
            item.callback = self._store(key, item)
            self.add_item(item)
        go = discord.ui.Button(label="Continue", style=discord.ButtonStyle.primary)
        go.callback = self.cont
        self.add_item(go)

    def _store(self, key, item):
        async def cb(i):
            self.vals[key] = item.values[0] if item.values else None
            await i.response.defer()
        return cb

    async def cont(self, i):
        if not can_use(i.user, "event"):
            return await open_panel(i, "events")
        if not self.vals["type"]:
            return await say(i, "Pick the event type first.")
        await i.response.send_modal(ActionModal(ACTIONS["event_post"], dict(self.vals), i))


async def pick_event(inter, act):
    await inter.response.send_message("**Event** • pick the type and options, then press **Continue**.",
                                      view=EventSetupView(inter.user.id), ephemeral=True)


async def run_event_post(inter, v, ctx):
    tzv = ctx.get("tz") or CENTRAL
    tzl = next((k for k, val in TZ_CHOICES.items() if val == tzv), "Central (CT)")
    host = ctx.get("host")
    host = (await get_member(inter.guild, host.id) if host is not None else None) or inter.user
    await event_cmd.callback(inter, app_commands.Choice(name=ctx["type"], value=ctx["type"]), host, v["time"],
                             v["date"], v["details"], app_commands.Choice(name=tzl, value=tzv),
                             ctx.get("ping", "yes") == "yes")


class GiveawaySetupView(PickView):
    def __init__(self, owner_id):
        super().__init__(owner_id)
        self.vals = {"entry": "all", "ping": "yes", "role": None, "host": None}
        self.entry = _opt_select("Who can enter", [("Everyone", "all"),
                                                   (f"{BOOSTER_ROLE} only", "boost")], "all")
        self.ping = _opt_select("Ping Events & Gamenights?", [("Ping the event role", "yes"), ("No ping", "no")], "yes")
        self.req = discord.ui.RoleSelect(placeholder="Required role (optional)", min_values=0, max_values=1)
        self.host = discord.ui.UserSelect(placeholder="Host (default: you)", min_values=0, max_values=1)
        for key, item in (("entry", self.entry), ("ping", self.ping), ("role", self.req), ("host", self.host)):
            item.callback = self._store(key, item)
            self.add_item(item)
        go = discord.ui.Button(label="Continue", style=discord.ButtonStyle.primary)
        go.callback = self.cont
        self.add_item(go)

    def _store(self, key, item):
        async def cb(i):
            self.vals[key] = item.values[0] if item.values else None
            await i.response.defer()
        return cb

    async def cont(self, i):
        if not can_use(i.user, "event"):
            return await open_panel(i, "events")
        await i.response.send_modal(ActionModal(ACTIONS["giveaway_post"], dict(self.vals), i))


async def pick_giveaway(inter, act):
    await inter.response.send_message("**Giveaway** • pick the options, then press **Continue**.",
                                      view=GiveawaySetupView(inter.user.id), ephemeral=True)


async def run_giveaway_post(inter, v, ctx):
    n = _int(v["winners"], 1, 20)
    if n is None:
        return await say(inter, "Winners must be a number from 1 to 20.")
    host = ctx.get("host")
    host = (await get_member(inter.guild, host.id)) if host is not None else None
    req_role = ctx.get("role")
    req_role = inter.guild.get_role(req_role.id) if req_role is not None else None
    await giveaway_start.callback(inter, v["prize"], n, v["duration"], host, v.get("requirements") or "",
                                  req_role, v.get("details") or "", ctx.get("ping", "yes") == "yes",
                                  ctx.get("entry") == "boost")


async def pick_giveaway_msg(inter, act):
    ending = act.key == "giveaway_end"
    gs = [(gid, g) for gid, g in STATE["giveaways"].items() if bool(g.get("done")) != ending]
    gs.sort(key=lambda x: -x[1].get("end", 0))
    if not gs:
        return await say(inter, "There's no running giveaway." if ending else "There's no ended giveaway to reroll.")
    view = PickView(inter.user.id)
    sel = discord.ui.Select(placeholder="Pick a giveaway", options=[
        discord.SelectOption(label=g["prize"][:100], value=gid,
                             description=(("Ends " if ending else "Ended ") + dt.datetime.fromtimestamp(
                                 g["end"], dt.timezone.utc).strftime("%b %d %H:%M UTC"))[:100]) for gid, g in gs[:25]])

    async def chosen(i):
        if not can_use(i.user, "event"):
            return await open_panel(i, "events")
        fn = giveaway_end if ending else giveaway_reroll
        await fn.callback(i, sel.values[0])
    sel.callback = chosen
    view.add_item(sel)
    await inter.response.send_message(f"**{act.title}** • pick the giveaway.", view=view, ephemeral=True)



# ── v1.5 revision 2: AutoMod defaults and settings (the auto-moderation section below reads them)
FLOOD_N, FLOOD_SECS = 6, 7
DUP_N, DUP_SECS = 4, 45
MENTION_LIMIT = 5
CAPS_MIN_LEN, CAPS_RATIO = 16, 0.75

# v1.5 revision 2: AutoMod settings (server owner only, /admin → AutoMod Settings). Kept in the state message, so they
# survive restarts. "mins" is the punishment: -1 = the strike ladder, 0 = message removed only, N = an N-minute
# timeout. The defaults are exactly the rules above (Joshua's v1.5 list).
AUTOMOD_DEFAULTS = {
    "scam": {"on": True, "mins": 1440},
    "invite": {"on": True, "mins": -1},
    "mentions": {"on": True, "n": MENTION_LIMIT, "mins": 10},
    "flood": {"on": True, "n": FLOOD_N, "secs": FLOOD_SECS, "mins": 5},
    "dup": {"on": True, "n": DUP_N, "secs": DUP_SECS, "mins": -1},
    "caps": {"on": True, "len": CAPS_MIN_LEN, "pct": int(CAPS_RATIO * 100), "mins": 0},
    "ladder": [0, 5, 60, 1440],   # 1st, 2nd, 3rd, 4th+ strike in 24 hours
}
AUTOMOD_NAMES = {"scam": "Scam links", "invite": "Server invites", "mentions": "Mass mentions",
                 "flood": "Message floods", "dup": "Repeated messages", "caps": "Caps walls",
                 "ladder": "Strike ladder"}
AM_MAX_MINS = 40320   # Discord's longest timeout: 28 days


def automod_settings():
    """Defaults with the owner's changes on top (a bad or missing value falls back to its default)."""
    saved = STATE.get("automod") or {}
    out = {}
    for k, dflt in AUTOMOD_DEFAULTS.items():
        if k == "ladder":
            lad = saved.get("ladder")
            ok_ = isinstance(lad, list) and len(lad) == 4 and all(isinstance(x, int) and 0 <= x <= AM_MAX_MINS
                                                                    for x in lad)
            out[k] = list(lad) if ok_ else list(dflt)
            continue
        cur = dict(dflt)
        for kk, v in (saved.get(k) or {}).items():
            if kk in dflt and type(v) is type(dflt[kk]):
                cur[kk] = v
        out[k] = cur
    return out


def am_minutes(rule):
    """strike()'s minutes for a rule: None = the strike ladder."""
    return None if rule.get("mins", -1) < 0 else rule["mins"]


def fmt_mins(n):
    if n < 0:
        return "Strike ladder"
    if n == 0:
        return "Removed"
    for unit, sec, word in (("d", 1440, "day"), ("h", 60, "hour")):
        if n % sec == 0:
            k = n // sec
            return f"{k} {word}{'' if k == 1 else 's'} timeout"
    return f"{n} min timeout"


def automod_lines(st=None):
    st = st or automod_settings()
    lad = st["ladder"]

    def onoff(r):
        return "On" if r["on"] else "**Off**"
    pun = lambda r: fmt_mins(r["mins"])
    return [
        (AUTOMOD_NAMES["scam"], f"{onoff(st['scam'])} • {pun(st['scam'])}"),
        (AUTOMOD_NAMES["invite"], f"{onoff(st['invite'])} • {pun(st['invite'])}"),
        (AUTOMOD_NAMES["mentions"], f"{onoff(st['mentions'])} • {st['mentions']['n']}+ mentions or @everyone • "
                                    f"{pun(st['mentions'])}"),
        (AUTOMOD_NAMES["flood"], f"{onoff(st['flood'])} • {st['flood']['n']} messages in {st['flood']['secs']} s • "
                                 f"{pun(st['flood'])}"),
        (AUTOMOD_NAMES["dup"], f"{onoff(st['dup'])} • same message {st['dup']['n']}× in {st['dup']['secs']} s • "
                               f"{pun(st['dup'])}"),
        (AUTOMOD_NAMES["caps"], f"{onoff(st['caps'])} • {st['caps']['len']}+ letters, {st['caps']['pct']}% caps • "
                                f"{pun(st['caps'])}"),
        (AUTOMOD_NAMES["ladder"], " • ".join(f"{n} {fmt_mins(m)}" for n, m in zip(("1st", "2nd", "3rd", "4th+"), lad))),
    ]


def automod_embed():
    e = embed("Mushin's AutoMod Settings • 警", "Server owner only. Pick a rule to change it. Staff are never "
              "auto-moderated. Punishment: **ladder** (the strike ladder), **removed** (message removed only) or a "
              "timeout like **10m**, **1h**, **1d** (max 28d).", "Moderation", RED)
    for n, v in automod_lines():
        e.add_field(name=n, value=v, inline=False)
    return e


# ── v1.5 revision 2: /guild → Terminate (Quorum+)
TERMINATE_EXTRA = (BUSTER_CALL_ID, GUILD_ADMIN_ID)   # guild duties that go with a rank


def guild_roles_of(member):
    """The rank and guild roles Terminate takes away: ranks, Authority categories, Buster Call, the 職・Staff
    section (Guild Administrator, Events Coordinator) and their district role. Cosmetic, picker, honours, mastery and
    custom roles stay."""
    g = member.guild
    staff = {r.id for r in divider_section(g, STAFF_DIVIDER)}
    dist = {int(d["role"]) for d in STATE["districts"].values() if d.get("role")}
    return [r for r in member.roles if not r.is_default() and (is_rank(g, r) or r.id in CATEGORY_IDS
            or r.id in TERMINATE_EXTRA or r.id in staff or r.id in dist)]


async def roblox_remove_member(member):
    """Kick them from the Mushin Roblox group. Stub until the group exists (ROBLOX_GROUP_ID is None)."""
    if not ROBLOX_GROUP_ID:
        return None
    return None  # wired up once the group and its holder account exist


async def terminate_member(inter, member, reason):
    g, u = inter.guild, inter.user
    if not is_quorumish(u):
        return await say(inter, "Only Quorum+ can terminate members.")
    if member.bot:
        return await say(inter, "Bots aren't Mushin members.")
    err = hierarchy_error(inter, member)
    if err:
        return await say(inter, err)
    rank = top_rank(member)
    if rank is None:
        return await say(inter, f"{member.mention} isn't a ranked Mushin member.")
    strip = guild_roles_of(member)
    trav = role(g, "Traveler")
    keep = [r for r in member.roles if not r.is_default() and r not in strip]
    if trav is not None and trav not in keep:
        keep.append(trav)
    await inter.response.defer(ephemeral=True)
    try:
        await member.edit(roles=keep, reason=f"Terminated by {u}: {reason}"[:500])
    except discord.HTTPException as ex:
        return await inter.followup.send(f"Couldn't terminate them: {ex.text or ex}", ephemeral=True)
    for d in STATE["districts"].values():  # a terminated Shogun no longer leads their district
        if d.get("shogun") == member.id:
            d["shogun"] = None
            qlog(log_embed(f"District needs a Shogun • {d['name']}", f"{member.mention} was terminated. Quorum+, "
                           "set a new Shogun in **/district**.", AMBER))
    save_state()
    await roblox_remove_member(member)  # no-op until the Mushin Roblox group exists
    audit(u.id, "terminate", member.id, f"{rank.name}: {reason}")
    qlog(log_embed("Member terminated • 位", None, RED,
                   [("Member", f"{member.mention} ({member})"), ("Rank", rank.mention),
                    ("Removed", ", ".join(r.mention for r in strip)[:1024] or "—"),
                    ("Now", trav.mention if trav else "Traveler"), ("Reason", reason), ("By", u.mention)]))
    await inter.followup.send(f"{member.mention} was terminated from Mushin: their rank and guild roles are gone and "
                              f"they're a {trav.mention if trav else 'Traveler'} again.", ephemeral=True,
                              allowed_mentions=NO_PINGS)


async def run_terminate(inter, v, ctx):
    m = await _need_member(inter, v["member"])
    if m:
        await terminate_member(inter, m, v["reason"])


# ── v1.5 revision 2: /admin → AutoMod Settings (server owner only)
_ONOFF = [("On", "on"), ("Off", "off")]


def _am_default(rule, key):
    def f(inter, ctx):
        st = automod_settings()
        if rule == "ladder":
            m = st["ladder"][int(key)]
            return "removed" if m == 0 else _dur_text(m)
        r = st[rule]
        if key == "on":
            return "on" if r["on"] else "off"
        if key == "mins":
            return "ladder" if r["mins"] < 0 else "removed" if r["mins"] == 0 else _dur_text(r["mins"])
        return str(r[key])
    return f


def _dur_text(mins):
    for unit, sec in (("d", 1440), ("h", 60)):
        if mins % sec == 0:
            return f"{mins // sec}{unit}"
    return f"{mins}m"


def parse_punishment(text, allow_ladder=True):
    """'ladder' -> -1, 'removed'/'0' -> 0, '10m'/'1h'/'1d' -> minutes (max 28 days). None when it can't be read."""
    t = (text or "").strip().lower()
    if t in ("ladder", "strike ladder", "strikes") and allow_ladder:
        return -1
    if t in ("removed", "remove", "0", "none", "delete"):
        return 0
    d = parse_duration(t) if re.fullmatch(r"\d+\s*[wdhms]?", t) else None
    if d is None:
        return None
    mins = int(d.total_seconds() // 60)
    return mins if 1 <= mins <= AM_MAX_MINS else None


AM_NUMS = {  # rule: (key, label, low, high)
    "mentions": [("n", "Mentions to trigger", 2, 50)],
    "flood": [("n", "Messages", 3, 30), ("secs", "Within (seconds)", 2, 120)],
    "dup": [("n", "Same message how many times", 2, 20), ("secs", "Within (seconds)", 5, 600)],
    "caps": [("len", "Minimum letters", 5, 500), ("pct", "Caps percentage", 50, 100)],
}


def _am_fields(rule):
    if rule == "ladder":
        return [Field(str(i), "text", f"{n} strike in 24 hours", "removed, or a timeout like 5m, 1h, 1d",
                      max_length=10, default=_am_default("ladder", str(i)))
                for i, n in enumerate(("1st", "2nd", "3rd", "4th+"))]
    out = [Field("on", "choice", "Status", choices=_ONOFF, default=_am_default(rule, "on"))]
    for key, label, lo, hi in AM_NUMS.get(rule, ()):
        out.append(Field(key, "text", label, f"{lo}-{hi}", max_length=4, default=_am_default(rule, key)))
    out.append(Field("mins", "text", "Punishment", "ladder, removed, or a timeout like 10m, 1h, 1d (max 28d)",
                     max_length=10, default=_am_default(rule, "mins")))
    return out


async def run_automod_rule(inter, v, ctx):
    if inter.user.id != inter.guild.owner_id:
        return await say(inter, "Only the server owner can change AutoMod settings.")
    rule = ctx["rule"]
    saved = STATE.setdefault("automod", {})
    if rule == "ladder":
        lad = []
        for i in range(4):
            m = parse_punishment(v.get(str(i)), allow_ladder=False)
            if m is None:
                return await say(inter, "Each strike needs **removed** or a timeout like 5m, 1h or 1d (max 28d).")
            lad.append(m)
        new = lad
    else:
        new = {"on": (v.get("on") or "on") == "on"}
        for key, label, lo, hi in AM_NUMS.get(rule, ()):
            n = _int(v.get(key), lo, hi)
            if n is None:
                return await say(inter, f"{label} must be a number from {lo} to {hi}.")
            new[key] = n
        m = parse_punishment(v.get("mins"))
        if m is None:
            return await say(inter, "Punishment must be **ladder**, **removed**, or a timeout like 10m, 1h or 1d "
                                    "(max 28d).")
        new["mins"] = m
    old = dict(automod_lines())[AUTOMOD_NAMES[rule]]
    saved[rule] = new
    save_state()
    now_line = dict(automod_lines())[AUTOMOD_NAMES[rule]]
    audit(inter.user.id, "automod settings", None, f"{AUTOMOD_NAMES[rule]}: {now_line}")
    qlog(log_embed("AutoMod settings changed • 警", None, AMBER, [("Rule", AUTOMOD_NAMES[rule]), ("Was", old),
                                                                  ("Now", now_line), ("By", inter.user.mention)]))
    await inter.response.send_message(embed=automod_embed(), ephemeral=True)


class AutoModView(PickView):
    def __init__(self, owner_id):
        super().__init__(owner_id)
        self.rule = discord.ui.Select(placeholder="Pick a rule to change", options=[
            discord.SelectOption(label=v, value=k) for k, v in AUTOMOD_NAMES.items()])
        self.rule.callback = self.chosen
        self.add_item(self.rule)
        reset = discord.ui.Button(label="Reset to defaults", style=discord.ButtonStyle.danger)
        reset.callback = self.reset
        self.add_item(reset)

    async def chosen(self, i):
        if i.user.id != i.guild.owner_id:
            return await say(i, "Only the server owner can change AutoMod settings.")
        rule = self.rule.values[0]
        await i.response.send_modal(ActionModal(ACTIONS[f"am_{rule}"], {"rule": rule}, i))

    async def reset(self, i):
        if i.user.id != i.guild.owner_id:
            return await say(i, "Only the server owner can change AutoMod settings.")
        STATE["automod"] = {}
        save_state()
        audit(i.user.id, "automod settings", None, "reset to defaults")
        qlog(log_embed("AutoMod settings reset • 警", "Every rule is back to its default.", AMBER,
                       [("By", i.user.mention)]))
        await i.response.send_message(embed=automod_embed(), ephemeral=True)


async def pick_automod(inter, act):
    if inter.user.id != inter.guild.owner_id:
        return await say(inter, "Only the server owner can change AutoMod settings.")
    await inter.response.send_message(embed=automod_embed(), view=AutoModView(inter.user.id), ephemeral=True)


# ── the action list: (group order = order shown). req keys match /mushin → Commands (can_use).
_member = lambda label="Member", desc=None: Field("member", "user", label, desc)
_reason = Field("reason", "long", "Reason", max_length=500)
_chan = Field("channel", "channel", "Channel", "Leave empty for this channel.", required=False)
B_DANGER, B_PRIMARY, B_SUCCESS = discord.ButtonStyle.danger, discord.ButtonStyle.primary, discord.ButtonStyle.success
ACT_LIST = [
    # /admin 管
    Act("warn", "admin", "Warn", "exec", "Warns the user and DMs them. 3 warnings is a 1 hour timeout and 5 warnings "
        "goes to the Quorum.", run_warn, [_member(), _reason]),
    Act("unwarn", "admin", "Unwarn", "exec", "Clears the user's warnings and AutoMod strikes and DMs them.", run_unwarn,
        [_member()]),
    Act("timeout", "admin", "Timeout", "exec", "Times out the user for up to 28 days and DMs them.", run_timeout,
        [_member(), Field("duration", "text", "Duration", "e.g. 10m, 1h, 2d (max 28d)", max_length=20), _reason]),
    Act("untimeout", "admin", "Untimeout", "exec", "Removes the user's timeout and DMs them.", run_untimeout,
        [_member()]),
    Act("kick", "admin", "Kick", "exec", "DMs the user, then kicks them from the server.", run_kick,
        [_member(), _reason], B_DANGER),
    Act("ban", "admin", "Ban", "quorum", "DMs the user, then bans them from the server.", run_ban,
        [_member(), _reason, Field("days", "choice", "Delete their messages", "From the last 0-7 days",
                                   default="0", choices=[(f"{n} day(s)", str(n)) for n in range(8)])], B_DANGER),
    Act("unban", "admin", "Unban", "quorum", "Unbans a user by their ID.", run_unban,
        [Field("user_id", "text", "User ID", "The banned user's ID (numbers only)", max_length=25)]),
    Act("purge", "admin", "Purge", "exec", "Deletes up to 100 recent messages in this channel. Panels are never "
        "deleted.", run_purge, [Field("amount", "text", "How many messages", "1-100", max_length=3),
                                Field("member", "user", "Only this member's messages", "Optional", required=False)]),
    Act("slowmode", "admin", "Slowmode", "exec", "Sets slowmode in a channel. 0 turns it off.", run_slowmode,
        [Field("seconds", "text", "Seconds", "0-21600 (0 turns it off)", max_length=5), _chan]),
    Act("lock", "admin", "Lock", "exec", "Locks a channel so only Executive+ can talk.", run_lock, [_chan]),
    Act("unlock", "admin", "Unlock", "exec", "Unlocks a locked channel.", run_unlock, [_chan]),
    Act("sticky_set", "admin", "Sticky Set", "exec", "Keeps a message at the bottom of this channel.", run_sticky_set,
        [Field("message", "long", "Sticky message", "Kept at the bottom of this channel", max_length=4000)]),
    Act("sticky_remove", "admin", "Sticky Remove", "exec", "Removes this channel's sticky message.",
        run_sticky_remove),
    Act("audit", "admin", "Audit", "trustee", "Shows the user's moderation history and warnings. Actions Against "
        "(warnings received, AutoMod strikes, staff actions on them) and Actions Made (warnings given, staff actions).",
        run_audit, [_member()], B_PRIMARY),
    Act("automod", "admin", "AutoMod Settings", "owner", "Turns AutoMod rules on or off and changes their limits, "
        "punishments and the strike ladder.", None, pick=pick_automod),
    # /guild 組
    Act("mission", "guild", "Mission", "trustee", "Assigns Mushin a mission in the mission board. Missions delete "
        "after 12 hours.", run_mission, [Field("mission", "long", "Mission", "What Mushin needs to do (what, where, "
                                               "when)", max_length=1500)], B_PRIMARY),
    Act("bounty", "guild", "Bounty", "trustee", "Puts a bounty on a player and adds them to the enemies list. DMs them "
        "if they're in the server.", run_bounty,
        [Field("roblox", "text", "Roblox username", "Leave empty to use the Roblox account their Discord verified",
               required=False, max_length=60),
         Field("reward", "text", "Reward", "Anything", max_length=500),
         Field("discord_user", "user", "Their Discord account", "Optional: if they're in this server",
               required=False),
         Field("details", "long", "Details", "Why (optional)", required=False, max_length=1000)], B_DANGER),
    Act("rank", "guild", "Rank", "exec", "Ranks the user in the discord and Roblox group. Usually used for "
        "promotions and demotions.", run_rank,
        [_member(), Field("rank", "choice", "New rank", choices=[(RANK_RENAMES.get(n, n), n) for n in RANK_IDS])]),
    Act("role", "guild", "Role", "exec", "Gives the user a role with a reason. Usually used for mastery and custom "
        "roles.", run_role, [_member(), Field("role", "role", "Role"), Field("reason", "long", "Reason",
                                                                            "Kept in the logs", max_length=500)]),
    Act("contract", "guild", "Contract", "quorum", "Creates, modifies or terminates a contract with an ally, enemy or "
        "other organization. Shows on the allies or enemies board.", None, pick=pick_contract),
    Act("terminate", "guild", "Terminate", "quorum", "Removes a ranked member from the guild: takes their rank and "
        "guild roles, makes them a Traveler and logs it. Also removes them from the Roblox group once it exists.",
        run_terminate, [_member(), Field("reason", "long", "Reason", "Kept in the logs", max_length=500)], B_DANGER),
    # /events 祭
    Act("event", "events", "Event", "event", "Announces an event in the events channel. Pings the event role unless "
        "you pick no.", None, pick=pick_event, style=B_PRIMARY),
    Act("giveaway_start", "events", "Start Giveaway", "event", f"Starts a giveaway in the events channel, open to "
        f"everyone or to {BOOSTER_ROLE} only. Pings the event role unless you pick no.",
        None, pick=pick_giveaway, style=B_SUCCESS),
    Act("giveaway_end", "events", "End Giveaway", "event", "Ends a giveaway early and picks the winners.", None,
        pick=pick_giveaway_msg),
    Act("giveaway_reroll", "events", "Reroll Giveaway", "event", "Picks new winners for a giveaway that ended.", None,
        pick=pick_giveaway_msg),
    # /booster 神
    Act("vc_create", "booster", "Create Voice Chat", "perk", "Creates your own voice chat in the Voice category, named "
        "神・ and the name you choose. You can mute, deafen and move people in it. It closes after 5 minutes with "
        "nobody in it.", run_vc_create,
        [Field("name", "text", "Voice chat name (神・ is added for you)", required=False,
               max_length=PVC_NAME_MAX - len(PVC_PREFIX), placeholder="Leave empty to use your display name")],
        B_PRIMARY, title="Personal Voice Chat"),
    Act("vc_lock", "booster", "Lock Voice Chat", "perk", "Locks your voice chat so nobody new can join.", run_vc_lock),
    Act("vc_unlock", "booster", "Unlock Voice Chat", "perk", "Unlocks your voice chat.", run_vc_unlock),
    Act("vc_close", "booster", "Close Voice Chat", "perk", "Closes your voice chat now.", run_vc_close, (), B_DANGER),
    Act("crole", "booster", "Custom Role", "perk", "Your one custom role: pick its name and colour, and change them "
        "anytime. Boosters' roles are deleted when their boost ends.",
        run_crole, [Field("name", "text", "Role name", max_length=CROLE_NAME_MAX, default=_crole_default("name")),
                    Field("colour", "text", "Colour", "A hex colour, like #FF8800", max_length=7,
                          default=_crole_default("colour"))], B_SUCCESS, title="Custom Role"),
    Act("crole_remove", "booster", "Remove Custom Role", "perk", "Deletes your custom role.", run_crole_remove,
        (), B_DANGER),
    # /district 区
    Act("district_create", "district", "Create", "quorum", "Creates a district: a category with announcements, "
        "chat, missions and information, and a district role. Quorum+ pick its Shogun, who runs it.",
        run_district_create,
        [Field("name", "text", "District name", "Shown as \"<name> District\"", max_length=DISTRICT_NAME_MAX),
         Field("shogun", "user", "Shogun", "The district's captain (any member)")], B_SUCCESS, title="New District"),
    Act("district_rename", "district", "Rename", "dmanage", "Renames a district (its Shogun or Quorum+).",
        run_district_rename, [Field("name", "text", "New name", max_length=DISTRICT_NAME_MAX)], pick=pick_district),
    Act("district_shogun", "district", "Set Shogun", "quorum", "Sets a district's Shogun (any member). The Shogun "
        "runs the district.", run_district_shogun, [Field("shogun", "user", "New Shogun", "Any member")],
        pick=pick_district),
    Act("district_add", "district", "Add Member", "dmanage", "Adds a member to a district (one district per member).",
        run_district_add, [_member()], B_PRIMARY, pick=pick_district),
    Act("district_remove", "district", "Remove Member", "dmanage", "Removes a member from a district.",
        run_district_remove, [_member()], pick=pick_district),
    Act("district_add_rank", "district", "Add Rank", "dmanage", "Adds a district rank, up to five per district.",
        district_extension("add_rank"), [Field("name", "text", "Rank name", max_length=45)], pick=pick_district),
    Act("district_remove_rank", "district", "Remove Rank", "dmanage", "Removes a rank created in this district.",
        district_extension("remove_rank"), [Field("name", "text", "Rank name", max_length=45),
        Field("confirm", "text", "Type DELETE", max_length=6)], pick=pick_district),
    Act("district_promote", "district", "Promote", "dmanage", "Moves a member up one district rank.",
        district_extension("promote"), [_member()], pick=pick_district),
    Act("district_demote", "district", "Demote", "dmanage", "Moves a member down one district rank.",
        district_extension("demote"), [_member()], pick=pick_district),
    Act("district_add_channel", "district", "Add Channel", "dmanage", "Adds a text or voice channel, up to ten per district.",
        district_extension("add_channel"), [Field("name", "text", "Channel name", max_length=45),
        Field("type", "choice", "Channel type", choices=[("Text", "text"), ("Voice", "voice")])], pick=pick_district),
    Act("district_remove_channel", "district", "Remove Channel", "dmanage", "Removes an extra channel from the district.",
        district_extension("remove_channel"), [Field("channel", "district_channel", "District channel"),
        Field("confirm", "text", "Type DELETE", max_length=6)], pick=pick_district),
    Act("district_info", "district", "Info", "member", "Shows a district: Shogun, members and channels.",
        run_district_info, pick=pick_district),
    Act("district_list", "district", "List", "member", "Lists every district.", run_district_list),
    Act("district_disband", "district", "Disband", "quorum", "Disbands a district: removes its channels, category "
        "and role.", run_district_disband, (), B_DANGER, pick=pick_district),
    # /mushin 無
    Act("info_me", "mushin", "My Card", "traveler", "Shows your Mushin card. Rank, Authority, Roblox username and "
        "roles.", run_info_me, (), B_PRIMARY),
    Act("info_member", "mushin", "Member Card", "traveler", "Shows a member's Mushin card.", run_info_member,
        [_member()]),
    Act("mastery", "mushin", "Mastery", "all", "Shows every occupation (Doctor, Crafting, Cooking, Navigation, "
        "Mining, Woodcutting, Fishing, Thieving and Shipwright), its mastery role and how many members hold it.",
        run_mastery),
    Act("commands", "mushin", "Commands", "all", "Shows every command you can use.", run_commands),
    Act("wiki", "mushin", "Wiki", "all", "Looks up info on the official Rell Seas wiki. Coming soon.", run_wiki,
        [Field("type", "choice", "What to look up", choices=[(t, t) for t in WIKI_TYPES]),
         Field("query", "text", "Name", required=False, max_length=100)]),
    Act("verify", "mushin", "Verify", "all", "Links your Roblox account to Mushin. Coming soon. Once linked, "
        "commands fill in your Roblox username when you leave it blank.", run_verify,
        [Field("roblox", "text", "Roblox username", required=False, max_length=60, default=_linked_default)]),
    # hidden steps (reached from a picker, never shown as buttons)
    Act("event_post", "_", "Event", "event", "", run_event_post,
        [Field("date", "text", "Date", "e.g. Dec 14, 12/14, Saturday or tomorrow", max_length=40),
         Field("time", "text", "Time", "e.g. 8 PM or 20:30", max_length=20),
         Field("details", "long", "Details", "What's happening and where to meet", max_length=2000)],
        title="Mushin's Event • 祭"),
    Act("giveaway_post", "_", "Giveaway", "event", "", run_giveaway_post,
        [Field("prize", "text", "Prize", max_length=200),
         Field("winners", "text", "Winners", "1-20", max_length=2, default="1"),
         Field("duration", "text", "Duration", "e.g. 30m, 1h, 2d (1m to 30d)", max_length=20),
         Field("requirements", "text", "Requirements", "Anything entrants must do (optional)", required=False,
               max_length=500),
         Field("details", "long", "Details", "Optional", required=False, max_length=1000)],
        title="Mushin's Giveaway • 賞"),
] + [Act(f"am_{k}", "_", AUTOMOD_NAMES[k], "owner", "", run_automod_rule, _am_fields(k),
         title=f"AutoMod • {AUTOMOD_NAMES[k]}") for k in AUTOMOD_DEFAULTS]
ACTIONS = {a.key: a for a in ACT_LIST}
PANELS = {  # command: (title, what it holds)
    "admin": ("Mushin's Administration • 管", "Mushin’s administration keeps the server safe and in order. "
              "Mushin Moderators and Mushin Administrators use these tools to moderate members and channels."),
    "guild": ("Mushin's Guild • 組", "Missions, bounties, ranks, roles, contracts and terminations."),
    "events": ("Mushin's Events • 祭", "Mushin’s events bring members together for game nights, raids, trainings "
               "and giveaways. Every event and giveaway is posted in <#1571648368839491674>."),
    "booster": ("Mushin's Divine Perks • 神", "Divine Generals are the members who boost the Mushin Empire. "
                "Boosting unlocks the perks below."),
    "district": ("Mushin's Districts • 区", "Mushin's districts, each led by its Shogun."),
    "mushin": ("Mushin • 無心", "Your Mushin card, mastery roles, commands, the wiki and Roblox verification."),
}


# /mushin → Commands lists every panel action the caller may use, then /support. Same wording as the panels.
COMMAND_HELP = tuple((f"/{a.group} → {a.label}", a.req, a.desc) for g_ in ("mushin", "district", "booster", "events",
                                                                          "guild", "admin")
                     for a in ACT_LIST if a.group == g_) + (
    ("/support", "all", "Shows the support panel."),
)


def panel_actions(member, group):
    groups = ("mushin", "guild") if group == "mushin" else (group,)
    return [a for a in ACT_LIST if a.group in groups and a.key not in {"commands", "district_info", "district_list"}
            and act_allowed(member, a)]


def panel_colour(guild, group):
    """v1.5 revision 2: the booster panel takes Divine General's colour; the rest the Mushin hue."""
    return divine_colour(guild) if group == "booster" else C.BLUE


def act_style(a):
    """Panel actions are blurple, except the red /admin controls."""
    return discord.ButtonStyle.danger if a.group == "admin" else discord.ButtonStyle.primary


PANEL_DIVIDER = "━━━━━━━━━━━━━━━━━━━━━━━━"
MUSHIN_ADMIN_TITLE = "[+] Mushin Administrator"
DIRECTORY_CHANNELS = (
    ("申", CH["apply"], "Apply to join Mushin as a {page}"),
    ("報", CH["info"], "Learn about Mushin and Rell Seas"),
    ("告", CH["announcements"], "Announcements for the Mushin Empire"),
    ("規", CH["rules"], "Read the rules and guidelines"),
    ("集", CH["lounge"], "Community chat for all players"),
)
TOOLS_LABELS = {"mushin": "Mushin Management", "district": "District Management",
                "booster": "Divine Abilities", "admin": "Server Management",
                "events": "Event Configuration"}
PANEL_SIGILS = {"mushin": "無", "district": "区", "booster": "神", "admin": "管", "events": "祭"}


def panel_section(title, lines):
    """A bold section label stays subordinate to Discord's native embed title."""
    body = "\n".join(lines)
    return f"**{title}**\n{body}" if title else body


def panel_sections(intro, *sections):
    return f"\n\n{PANEL_DIVIDER}\n\n".join([intro, *(s for s in sections if s)])


def mushin_directory(guild):
    admin = role(guild, MUSHIN_ADMIN_TITLE)
    stewards = []
    for m in getattr(admin, "members", ()):
        r = top_rank(m)
        stewards.append(f"管 • {m.mention}" + (f" » {r.mention}" if r else ""))
    page = rank_role(guild, "Associate")
    links = [f"{sigil} • <#{cid}> » {label.format(page=page.mention if page else '@Page')}"
             for sigil, cid, label in DIRECTORY_CHANNELS]
    intro = (f"*“{C.MOTTO}”*\n\nWelcome to the Mushin Empire Directory. Here you’ll find the administrators "
             "and important channels you need. If you need assistance, contact a member of Mushin’s Administration.")
    return panel_sections(intro, panel_section("MUSHIN’S ADMINISTRATION",
                                              stewards or ["No administrators are listed."]),
                          panel_section("MUSHIN’S DIRECTORY", links))


def panel_embed(member, group):
    if group == "mushin":
        return embed("Mushin's Empire Directory • 無", mushin_directory(member.guild), "Directory", C.BLUE)
    title, blurb = PANELS[group]
    if group == "district":
        blurb = ("Districts are the divisions of the Mushin Empire. Use the roster to see who leads each district "
                 "and where each member serves; Shoguns lead their own districts on expeditions.")
        districts = []
        for d in sorted(STATE["districts"].values(), key=lambda d: d["name"].casefold()):
            sid = d.get("shogun")
            people = sorted(district_members(member.guild, d), key=lambda m: m.display_name.casefold())
            lines = [f"将 • <@{sid}> » Shogun" if sid else "将 • Unassigned"]
            lines.extend(f"階 • {m.mention}" for m in people if m.id != sid)
            count = len({m.id for m in people} | ({sid} if sid else set()))
            districts.append(panel_section(f"{d['name'].upper()} DISTRICT · {count} MEMBER{'S' if count != 1 else ''}", lines))
        blurb = panel_sections(blurb, *(districts or ["No districts yet."]))
    elif group == "booster":
        divine = role(member.guild, BOOSTER_ROLE)
        dm = divine.mention if divine else BOOSTER_ROLE
        blurb = panel_sections(f"Thank you for supporting the Mushin Empire. Members who boost the server receive "
                               f"{dm} and unlock a personal voice channel, a custom role and extra chances in giveaways.",
            "\n\n".join((
                "声 • **Personal Voice Chat**\nOpen your own voice channel with the 神・ prefix and a name you choose.",
                "役 • **Custom Role**\nPick the name and colour of your own Discord role.",
                f"贈 • **Divine General Giveaways**\nEnter giveaways reserved for members with {dm}.",
                "倍 • **Double Giveaway Entries**\nGet two entries when you enter a normal giveaway.",
            )))
    elif group == "admin":
        title = "Mushin's Administration • 管"
        a = role(member.guild, MUSHIN_ADMIN_TITLE)
        m = role(member.guild, "[+] Mushin Moderator")
        blurb = panel_sections(
            "Welcome to Mushin’s Administration. This panel shows who handles member conduct and channel moderation; "
            "these roles grant bot tools only, not Discord permissions.",
            f"管 • {a.mention if a else MUSHIN_ADMIN_TITLE}\nHandles bans and appeals, removes batches of messages, and keeps recurring notices visible."
            f"\n\n監 • {m.mention if m else '[+] Mushin Moderator'}\nIssues warnings and timeouts, handles kicks, and manages slowmode and channel locks.")
    elif group == "events":
        title = "Mushin's Events • 祭"
        ec = role(member.guild, "[-] Events Coordinator")
        blurb = panel_sections(
            "Welcome to Mushin’s Events. Find out when the Empire is gathering for raids, training, game nights "
            f"and giveaways; every event and giveaway is posted in <#{CH['events']}>.",
            "祭 • **Event**\nCheck the event post for the start time and details before you join a raid, training session or game night."
            "\n\n贈 • **Giveaway**\nPress **Enter** on a giveaway post to join the draw."
            +(f"\n\nIf you want to contribute to an event or giveaway, contact an {ec.mention}." if ec else ""))
    return embed(title, blurb[:4096], "Commands", RED if group == "admin" else panel_colour(member.guild, group))


def tools_embed(member, group, actions):
    title = panel_embed(member, group).title.split(" • ", 1)[0]
    label, sigil = TOOLS_LABELS[group], PANEL_SIGILS[group]
    blocks = [f"**{sigil} • {a.label}**\n{a.desc}" for a in actions]
    desc = panel_sections("Choose a tool to open it.", panel_section(label.upper(), ["\n\n".join(blocks)]))
    return embed(f"{title} » Mushin's {label} • {sigil}", desc[:4096], "Commands",
                 RED if group == "admin" else panel_colour(member.guild, group))


class ToolsEntryView(discord.ui.View):
    def __init__(self, user_id, group):
        super().__init__(timeout=900)
        self.user_id, self.group = user_id, group
        button = discord.ui.Button(label=TOOLS_LABELS[group],
                                   style=discord.ButtonStyle.danger if group == "admin" else discord.ButtonStyle.primary)
        button.callback = self.open_tools
        self.add_item(button)

    async def open_tools(self, inter):
        if inter.user.id != self.user_id:
            return await inter.response.send_message("Run the command to open your own tools.", ephemeral=True)
        actions = panel_actions(inter.user, self.group)
        if not actions:
            return await open_panel(inter, self.group)
        await inter.response.send_message(embed=tools_embed(inter.user, self.group, actions),
                                          view=panel_view(inter.user, self.group), ephemeral=True,
                                          allowed_mentions=NO_PINGS)


class ActionButton(discord.ui.DynamicItem[discord.ui.Button], template=r"mushin:act:(?P<key>[a-z_]+)"):
    def __init__(self, key):
        a = ACTIONS.get(key)
        super().__init__(discord.ui.Button(label=a.label if a else key, style=act_style(a) if a else
                                           discord.ButtonStyle.secondary, custom_id=f"mushin:act:{key}"))
        self.key = key

    @classmethod
    async def from_custom_id(cls, inter, item, match):
        return cls(match["key"])

    async def callback(self, inter):
        a = ACTIONS.get(self.key)
        if a is None or a.group == "_":
            return await inter.response.send_message("That action no longer exists.", ephemeral=True)
        if not act_allowed(inter.user, a):
            return await open_panel(inter, "mushin" if a.group=="guild" else a.group)
        if a.pick is not None:
            return await a.pick(inter, a)
        if a.fields:
            return await inter.response.send_modal(ActionModal(a, {}, inter))
        await a.run(inter, {}, {})


def panel_view(member, group):
    v = discord.ui.View(timeout=None)
    for a in panel_actions(member, group)[:25]:
        v.add_item(ActionButton(a.key))
    return v


async def open_panel(inter, group):
    actions = panel_actions(inter.user, group)
    kwargs = {"view": ToolsEntryView(inter.user.id, group)} if actions else {}
    await inter.response.send_message(embed=panel_embed(inter.user, group), ephemeral=True,
                                      allowed_mentions=NO_PINGS, **kwargs)


@bot.tree.command(name="admin", description="Moderation: warn, timeout, kick, ban, purge, slowmode, lock, sticky, audit, AutoMod")
async def admin_panel(inter: discord.Interaction):
    await open_panel(inter, "admin")


@bot.tree.command(name="events", description="Announce events and run giveaways")
async def events_panel(inter: discord.Interaction):
    await open_panel(inter, "events")


@bot.tree.command(name="booster", description="Divine General perks: your own voice chat and custom role")
async def booster_panel(inter: discord.Interaction):
    await open_panel(inter, "booster")


@bot.tree.command(name="district", description="Mushin's districts: create, manage, info and list")
async def district_panel(inter: discord.Interaction):
    await open_panel(inter, "district")


@bot.tree.command(name="mushin", description="Your Mushin card, mastery, commands, wiki and Roblox verification")
async def mushin_panel(inter: discord.Interaction):
    await open_panel(inter, "mushin")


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
# v1.5 (Joshua, Dec 13): the slur filter and the emoji-wall rule are gone. Everything else below is unchanged.

# FLOOD_N, DUP_N, MENTION_LIMIT and the caps limits are defaults now: see AUTOMOD_DEFAULTS (command panels).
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
    if minutes is None:  # the strike ladder (the owner can change it in /admin → AutoMod Settings)
        lad = automod_settings()["ladder"]
        minutes = lad[min(len(warns), len(lad)) - 1]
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
    st = automod_settings()  # revision 2: the owner can switch rules off and change thresholds and punishments

    if st["scam"]["on"] and SCAM_RE.search(text):
        return await strike(msg, "Scam or phishing link", minutes=am_minutes(st["scam"]))
    if st["invite"]["on"] and INVITE_RE.search(text):
        return await strike(msg, "Server invites aren't allowed (Rule Ⅲ)", minutes=am_minutes(st["invite"]))
    uniq = {u.id for u in msg.mentions if not u.bot} | {r.id for r in msg.role_mentions}
    if st["mentions"]["on"] and (msg.mention_everyone or len(uniq) >= st["mentions"]["n"]):
        return await strike(msg, "Mass mentions aren't allowed (Rule Ⅲ)", minutes=am_minutes(st["mentions"]))
    if edited:
        return  # flood/duplicate/caps checks only apply to new messages

    q = recent[msg.author.id]
    q.append((now, text.strip().lower()))
    fl, du, ca = st["flood"], st["dup"], st["caps"]
    if fl["on"] and len([t for t, _ in q if now - t <= fl["secs"]]) >= fl["n"]:
        q.clear()
        try:
            await msg.channel.purge(limit=25, check=lambda x: x.author.id == msg.author.id,
                                    after=dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=fl["secs"] + 3))
        except discord.HTTPException:
            pass
        return await strike(msg, "Slow down, that's spam (Rule Ⅲ)", minutes=am_minutes(fl), delete=False)
    if du["on"] and text and sum(1 for t, c in q if c == text.strip().lower() and now - t <= du["secs"]) >= du["n"]:
        q.clear()
        return await strike(msg, "Repeated messages count as spam (Rule Ⅲ)", minutes=am_minutes(du))

    letters = [ch for ch in text if ch.isalpha()]
    if ca["on"] and len(letters) >= ca["len"] and \
            sum(ch.isupper() for ch in letters) / len(letters) >= ca["pct"] / 100:
        return await strike(msg, "Caps walls aren't allowed (Rule Ⅲ)", minutes=am_minutes(ca))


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
        f = discord.File(os.path.join(HERE, "assets", WELCOME_BANNER), filename=WELCOME_BANNER)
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
    try:  # v1.5: their custom role goes; a district they led needs a new Shogun
        await sync_custom_role(m.guild, m.id, left=True)
        await district_member_left(m.guild, m.id)
    except Exception as ex:
        print(f"leave: cleanup failed ({type(ex).__name__}: {ex})", flush=True)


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
    await keep_pvc_prefix(before, after)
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
    if p.channel_id == CH["mary"]:  # v1.5: a deleted join request card frees the member to ask again
        for uid, rec in list(STATE["apps"].items()):
            if rec.get("msg") == p.message_id:
                STATE["apps"].pop(uid, None)
                save_state()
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
                          BoardPageButton, GiveawayButton, ContractAgreementButton, ApplicationButton, ActionButton)
    bot.add_view(MissionView())
    bot.add_view(SupportView())
    bot.add_view(BackupAlertView())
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
                             ("missions", adopt_missions), ("booster perks", reconcile_perks)):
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
