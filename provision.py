"""One-time Mushin [RS] server provisioner (Discord REST, bot auth injected on the wire).

LEGACY (Dec 8-9, 2026). Do not run against the live server: it predates v1.3/v1.4 and would undo later changes.
Kept in step with the live server on Dec 11, 2026 for reference: Executive has no Discord permissions, Quorum and
Vice President have moderation perms only (no Administrator), [+] Guild Administrator has none (Roblox label only),
singular faction names, Buster Call in 特・Special, Shipwright occupation, 命・missions (was 命・orders).
"""
import json, time, sys, base64, os, requests

sys.path.insert(0, os.path.dirname(__file__))
from content import *  # noqa

API = "https://discord.com/api/v10"
G = "1567848255138566154"
ROOT = "/workspace/projects/d40566f4-d3a8-40ea-a00d-89535fe2e49c"
PA = f"{ROOT}/work/panel_assets"
S = requests.Session()
LOG = []


def call(method, path, **kw):
    for _ in range(8):
        r = S.request(method, API + path, **kw)
        if r.status_code == 429:
            time.sleep(float(r.json().get("retry_after", 1)) + 0.3)
            continue
        if r.status_code >= 400:
            print("ERR", method, path, r.status_code, r.text[:400])
            LOG.append((method, path, r.status_code, r.text[:300]))
            return None
        time.sleep(0.25)
        return r.json() if r.text else {}
    return None


step = sys.argv[1] if len(sys.argv) > 1 else "all"
roles = {r["name"]: r for r in call("GET", f"/guilds/{G}/roles")}
RID = lambda n: roles[n]["id"]

# ───────── ROLES ─────────
MOD = (1 << 1) | (1 << 2) | (1 << 7) | (1 << 13) | (1 << 22) | (1 << 23) | (1 << 24) | (1 << 27) | (1 << 34) | (1 << 40)
ADMIN = 8
SOV_MOD = (1 << 1) | (1 << 2) | (1 << 13) | (1 << 27) | (1 << 40)  # kick, ban, manage messages, nicknames, timeout (v1.4)
RENAME = {"Assosciate": "Associate"}

GROUPS = [
    ("位・Ranks", [("President", 0xF5C542, ADMIN, True), ("Vice President", 0xF0A44B, SOV_MOD, True),
                  ("Quorum", 0xE5484D, SOV_MOD, True), ("Executive", 0xD6457F, 0, True),
                  ("Trustee", 0xB57BFF, 0, True), ("Enforcer", 0x8E7CFF, 0, True),
                  ("Agent", 0x6E8BFF, 0, True), ("Associate", 0x5BB8F5, 0, True)]),
    ("員・Membership", [("Mushin Guild", 0xB9A7FF, 0, True), ("Allied Representative", 0x3DDC84, 0, True),
                       ("Traveler", 0xC3C9D4, 0, True)]),
    ("職・Staff", [("[+] Guild Administrator", 0xFF6B6B, 0, False), ("[!] Game Administrator", 0xFF9F43, 0, False),
                  ("[-] Events Coordinator", 0xFFD166, 0, False)]),
    ("賞・Honors", [("⭐️ ⭐️ ⭐️", 0xF4C542, 0, False), ("⭐️ ⭐️", 0xE2B33C, 0, False), ("⭐️", 0xC9A23A, 0, False)]),
    ("特・Special", [("Buster Call", 0xE74C3C, 0, False), ("Seraphim", 0xF06292, 0, False), ("Mentor", 0x4FC3F7, 0, False), ("♡ Lucoa", 0x7FB069, 0, False),
                    ("♡ Ilulu", 0xE58FB8, 0, False), ("♡ Fafnir", 0xA0A4AB, 0, False)]),
    ("派・Factions", [("Pirate", 0xE74C3C, 0, False), ("Marine", 0x3498DB, 0, False),
                     ("Seas Government", 0xE8ECEF, 0, False), ("Revolutionary", 0x2ECC71, 0, False),
                     ("Civilian", 0xC8A97E, 0, False)]),
    ("戦・Fighting Style", [(n, 0xF39C6B, 0, False) for n in ROLE_MENUS["style"][2]]),
    ("武・Weapon Class", [(n, 0x48C9B0, 0, False) for n in ROLE_MENUS["weapon"][2]]),
    ("業・Occupations", [(n, 0xA3D977, 0, False) for n in ROLE_MENUS["jobs"][2]]),
    ("遊・Player Type", [(n, 0x5DADE2, 0, False) for n in ROLE_MENUS["type"][2]]),
    ("機・Platform", [(n, 0x9FA8DA, 0, False) for n in ROLE_MENUS["platform"][2]]),
    ("域・Region", [(n, 0x80CBC4, 0, False) for n in ROLE_MENUS["region"][2]]),
    ("鈴・Pings", [(n, 0xF7DC6F, 0, False) for n in ROLE_MENUS["pings"][2]]),
]
DELETE = ["Spectator Faction", "Blacksmith"]  # v1.4: "Civilian" is a live faction role now; never delete it


def divider_name(label):
    return f"━━━━━━ {label} ━━━━━━"


if step in ("all", "roles"):
    for old, new in RENAME.items():
        if old in roles:
            call("PATCH", f"/guilds/{G}/roles/{roles[old]['id']}", json={"name": new})
    roles = {r["name"]: r for r in call("GET", f"/guilds/{G}/roles")}
    for n in DELETE:
        if n in roles:
            call("DELETE", f"/guilds/{G}/roles/{roles[n]['id']}")
    dividers = [r for r in call("GET", f"/guilds/{G}/roles")
                if set(r["name"]) <= set("―_━ ") or r["name"].startswith("━")]
    dividers.sort(key=lambda r: -r["position"])
    order = []  # top -> bottom role ids
    for i, (label, members) in enumerate(GROUPS):
        body = {"name": divider_name(label), "color": 0, "permissions": "0", "hoist": False, "mentionable": False}
        if i < len(dividers):
            d = call("PATCH", f"/guilds/{G}/roles/{dividers[i]['id']}", json=body)
        else:
            d = call("POST", f"/guilds/{G}/roles", json=body)
        order.append(d["id"])
        for name, color, perms, hoist in members:
            body = {"color": color, "permissions": str(perms), "hoist": hoist}
            if name in roles:
                r = call("PATCH", f"/guilds/{G}/roles/{roles[name]['id']}", json=body)
            else:
                r = call("POST", f"/guilds/{G}/roles", json={"name": name, "mentionable": False, **body})
            order.append(r["id"])
    for d in dividers[len(GROUPS):]:
        call("DELETE", f"/guilds/{G}/roles/{d['id']}")
    allr = call("GET", f"/guilds/{G}/roles")
    bot_role = next(r for r in allr if r.get("managed") and r["name"] == "Transponder Snail")
    unknown = [r["id"] for r in sorted(allr, key=lambda r: -r["position"])
               if r["id"] not in order and r["id"] != G and r["id"] != bot_role["id"]]
    seq = order + unknown
    n = len(seq)
    pos = [{"id": rid, "position": n - i} for i, rid in enumerate(seq)]
    pos.append({"id": bot_role["id"], "position": n + 1})
    call("PATCH", f"/guilds/{G}/roles", json=pos)
    print("roles done; unknown kept:", unknown)

roles = {r["name"]: r for r in call("GET", f"/guilds/{G}/roles")}

# ───────── CHANNELS ─────────
VIEW, SEND, CONNECT, HIST = 1 << 10, 1 << 11, 1 << 20, 1 << 16
THREADS = (1 << 35) | (1 << 36) | (1 << 38)
SPEAK_DENY = SEND | THREADS
CAT = {"gate": "1571647521120321668", "board": "1571647542523994303", "community": "1571647585142444074",
       "forums": "1571647605505523773", "voice": "1571647626082783272", "guild": "1571647749563355158"}
CAT_NAMES = {"gate": "Mushin Gate", "board": "Guild Board", "community": "Community", "forums": "Forums",
             "voice": "Voice", "guild": "Guild"}
RENAME_CH = {
    "1579619053079756941": "報・information",
    "1579774791727194202": "布・guild-announcements",
    "1571648842225426542": "舞・Mushin Hall", "1579621466939457556": "居・The Lounge",
    "1571648896877330453": "隊・Squad Room I", "1571648933803860038": "隊・Squad Room II",
    "1571648960488284192": "戦・Leviathan Comms A", "1571648987495407686": "戦・Leviathan Comms B",
    "1571649012543787159": "休・Sleeping",
    "1579775760422408332": "食・Lunch Room I", "1579775789933789224": "食・Lunch Room II",
    "1579775880572702811": "院・Quorum's Office",
}


def ow(rid, allow=0, deny=0):
    return {"id": rid, "type": 0, "allow": str(allow), "deny": str(deny)}


if step in ("all", "channels"):
    E = G
    MG = RID("Mushin Guild")
    RANKS_LOW = [RID(n) for n in ["Associate", "Agent", "Enforcer", "Trustee"]]
    EXEC, QUO = RID("Executive"), RID("Quorum")
    GADM, GAME = RID("[+] Guild Administrator"), RID("[!] Game Administrator")
    member_view = [ow(E, 0, VIEW | CONNECT), ow(MG, VIEW | CONNECT | HIST)]
    readonly = [ow(E, 0, VIEW | CONNECT), ow(MG, VIEW | HIST, SPEAK_DENY), ow(EXEC, SEND | THREADS)]
    guild_all = [ow(E, 0, VIEW | CONNECT)] + [ow(r, VIEW | CONNECT | HIST) for r in RANKS_LOW + [EXEC, QUO, GADM, GAME]]
    guild_ro = [ow(E, 0, VIEW | CONNECT)] + [ow(r, VIEW | HIST, SPEAK_DENY) for r in RANKS_LOW] + \
               [ow(r, VIEW | CONNECT | HIST | SEND) for r in [EXEC, QUO, GADM, GAME]]
    staff_only = [ow(E, 0, VIEW | CONNECT)] + [ow(r, VIEW | CONNECT | HIST) for r in [QUO, GADM, GAME]]
    cat_ow = {"gate": [ow(E, VIEW | HIST, SPEAK_DENY)], "board": readonly, "community": member_view,
              "forums": member_view, "voice": member_view, "guild": guild_all}
    for k, cid in CAT.items():
        call("PATCH", f"/channels/{cid}", json={"name": CAT_NAMES[k], "permission_overwrites": cat_ow[k]})
    chans = call("GET", f"/guilds/{G}/channels")
    for c in chans:
        if c["type"] == 4:
            continue
        body = {}
        if c["id"] in RENAME_CH:
            body["name"] = RENAME_CH[c["id"]]
        parent = next((k for k, v in CAT.items() if v == c.get("parent_id")), None)
        ows = cat_ow.get(parent)
        if c["id"] in ("1571648274983682068", "1571648295174938784"):  # apply, roles: members only, read-only
            ows = [ow(E, 0, VIEW), ow(MG, VIEW | HIST, SPEAK_DENY)]
        if parent == "guild":
            if c["id"] in ("1579774791727194202", "1579775316732149770"):
                ows = guild_ro
            elif c["id"] in ("1579775880572702811", "1571649049138954260"):
                ows = staff_only
        if c["name"] == "録・mod-logs":
            continue
        body["permission_overwrites"] = ows
        call("PATCH", f"/channels/{c['id']}", json=body)
    if not any(c["name"] == "録・mod-logs" for c in chans):
        ml = call("POST", f"/guilds/{G}/channels", json={
            "name": "録・mod-logs", "type": 0, "parent_id": CAT["guild"], "topic": "Transponder Snail AutoMod and member log.",
            "permission_overwrites": [ow(E, 0, VIEW | CONNECT)] + [ow(r, VIEW | HIST, SPEAK_DENY) for r in [EXEC, QUO, GADM]]})
        print("mod-logs", ml and ml["id"])
    print("channels done")

# ───────── GUILD, AUTOMOD, EMOJI ─────────
if step in ("all", "guild"):
    for rule in call("GET", f"/guilds/{G}/auto-moderation/rules") or []:
        call("DELETE", f"/guilds/{G}/auto-moderation/rules/{rule['id']}")
    chans = call("GET", f"/guilds/{G}/channels")
    ml = next(c for c in chans if c["name"] == "録・mod-logs")
    from PIL import Image
    import io
    im = Image.open(f"{PA}/server_icon.png").convert("RGBA").resize((512, 512), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "PNG")
    icon = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    call("PATCH", f"/guilds/{G}", json={
        "icon": icon, "system_channel_id": None, "rules_channel_id": "1571648256130416801",
        "public_updates_channel_id": ml["id"], "safety_alerts_channel_id": ml["id"],
        "description": "Mushin (無心) — a RELL Seas guild. Grow stronger, make friends, conquer the seas."})
    have = {e["name"] for e in call("GET", f"/guilds/{G}/emojis")}
    EM = {"rule_conduct": "r_conduct", "rule_info": "r_info", "rule_malicious": "r_malicious",
          "rule_content": "r_content", "rule_spam": "r_spam", "rule_voice": "r_voice", "rule_admin": "r_admin",
          "rule_tos": "r_tos", "info_hall": "i_guildhall", "info_ranks": "i_ranks", "info_join": "i_join",
          "info_snail": "i_snail", "info_alliances": "i_alliances", "info_starter": "i_starter",
          "info_fruits": "i_fruits", "info_haki": "i_haki", "info_orders": "i_orders"}
    for name, f in EM.items():
        if name in have:
            continue
        data = base64.b64encode(open(f"{ROOT}/bot/emoji/{f}.png", "rb").read()).decode()
        call("POST", f"/guilds/{G}/emojis", json={"name": name, "image": "data:image/png;base64," + data})
    print("guild done")

# ───────── PANELS ─────────
CH = {"welcome": "1571648237532741715", "rules": "1571648256130416801", "apply": "1571648274983682068",
      "roles": "1571648295174938784", "info": "1579619053079756941", "allies": "1571648387730636851",
      "enemies": "1571648407087612005", "orders": "1579775316732149770"}  # 命・missions since Dec 11
NOW = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def emb(title, desc, color, footer, **kw):
    e = {"title": title, "description": desc, "color": color}
    if footer:
        e |= {"footer": {"text": f"Mushin Guild • {footer}"}, "timestamp": NOW}
    e.update(kw)
    return e


def banner(ch, fname):
    with open(f"{PA}/{fname}", "rb") as f:
        return call("POST", f"/channels/{ch}/messages", files={"files[0]": (fname, f, "image/jpeg")},
                    data={"payload_json": json.dumps({"attachments": [{"id": 0, "filename": fname}]})})


def post(ch, **payload):
    payload.setdefault("allowed_mentions", {"parse": []})
    return call("POST", f"/channels/{ch}/messages", json=payload)


def select(cid, placeholder, options, mn=1, mx=1):
    return {"type": 1, "components": [{"type": 3, "custom_id": cid, "placeholder": placeholder,
                                       "min_values": mn, "max_values": mx, "options": options}]}


EMOJI_DIR = f"{ROOT}/bot/emoji"
ICON_MAP = {"r_conduct": "rule_conduct", "r_info": "rule_info", "r_malicious": "rule_malicious",
            "r_content": "rule_content", "r_spam": "rule_spam", "r_voice": "rule_voice", "r_admin": "rule_admin",
            "r_tos": "rule_tos", "i_guildhall": "info_hall", "i_ranks": "info_ranks", "i_join": "info_join",
            "i_snail": "info_snail", "i_alliances": "info_alliances", "i_starter": "info_starter",
            "i_fruits": "info_fruits", "i_haki": "info_haki", "i_orders": "info_orders"}
ICON_MAP.update({f"rn_{i}": f"rn_{i}" for i in range(1, 11)})

if step in ("all", "emoji"):
    have = {e["name"]: e["id"] for e in call("GET", f"/guilds/{G}/emojis")}
    for fn, name in ICON_MAP.items():
        path = f"{EMOJI_DIR}/{fn}.png"
        if not os.path.exists(path):
            print("missing", path); continue
        if name in have:
            call("DELETE", f"/guilds/{G}/emojis/{have[name]}")
        img = "data:image/png;base64," + base64.b64encode(open(path, "rb").read()).decode()
        call("POST", f"/guilds/{G}/emojis", json={"name": name, "image": img})
    print("emoji done")


def panel(ch, fname, color, embeds, components=None):
    """One message: the banner inside its own embed on top, then the panel embeds."""
    head = {"color": color, "image": {"url": f"attachment://{fname}"}}
    payload = {"embeds": [head] + embeds, "attachments": [{"id": 0, "filename": fname}],
               "allowed_mentions": {"parse": []}}
    if components:
        payload["components"] = components
    with open(f"{PA}/{fname}", "rb") as f:
        return call("POST", f"/channels/{ch}/messages", files={"files[0]": (fname, f, "image/png")},
                    data={"payload_json": json.dumps(payload)})


if step in ("all", "panels"):
    emojis = {e["name"]: e["id"] for e in call("GET", f"/guilds/{G}/emojis")}
    E_ = lambda n: {"id": emojis[n], "name": n} if n in emojis else None
    tag = lambda n: f"<:{n}:{emojis[n]}>" if n in emojis else ""
    N = lambda t: numerals(t, lambda n: tag(n) or None)
    for k, ch in CH.items():
        for m in call("GET", f"/channels/{ch}/messages?limit=50") or []:
            call("DELETE", f"/channels/{ch}/messages/{m['id']}")
    rm = lambda n: f"<@&{RID(n)}>"
    chm = lambda k: f"<#{CH[k]}>"

    # welcome
    panel(CH["welcome"], "banner_welcome.png", VIOLET, [emb("無心 • Welcome to Mushin", N(
        "This guild is a place for everyone to be whatever they want to be, and for dreams to be achieved "
        "within the seas of RELL.\n\n### Guild Access\n"
        f"Ⅰ. Read the guidelines in {chm('rules')}.\n"
        "Ⅱ. Press **I Acknowledge** to receive guild access.\n"
        f"Ⅲ. Join the guild in {chm('apply')}.\n"
        f"Ⅳ. Pick your roles in {chm('roles')} and check {chm('info')} for anything you need.\n\n"
        "*Thanks for joining our journey!*"), VIOLET, "Welcome")])

    # rules: banner + rules + acknowledgment in one message
    opts = []
    for k, v in RULES.items():
        num, name = split_label(v[0])
        o = {"label": name, "value": k, "description": f"Section {num}"}
        e_ = E_(f"rn_{ROMAN.index(num) + 1}") if num else None
        if e_: o["emoji"] = e_
        opts.append(o)
    index = "\n".join(f"{tag(v[1])} " + N(v[0]) for v in RULES.values())
    panel(CH["rules"], "banner_rules.png", VIOLET, [
        emb("Mushin Guild • Rules & Guidelines", RULES_INTRO + "\n\n" + index +
            f"\n\n-# Questions? Contact an {rm('Executive')} or {rm('Quorum')} for clarification.", VIOLET,
            None),
        emb("Rule Acknowledgment", ACK_TEXT.format(guild_role=rm("Mushin Guild")), VIOLET, "Rules & Guidelines")],
        [select("mushin:rules", "📜 Read a section…", opts),
         {"type": 1, "components": [{"type": 2, "style": 3, "label": "I Acknowledge", "emoji": {"name": "📜"},
                                     "custom_id": "mushin:accept"}]}])

    # apply
    panel(CH["apply"], "banner_main.png", VIOLET, [emb("Mushin Guild • Joining Mushin", JOIN_TEXT, VIOLET, "Joining Mushin")],
          [{"type": 1, "components": [{"type": 2, "style": 1, "label": "Join Mushin Guild", "emoji": {"name": "🐉"},
                                       "custom_id": "mushin:join"}]}])

    # roles
    def menu(k):
        ph, emo, names, mx = ROLE_MENUS[k]
        return select(f"mushin:roles:{k}", ph, [{"label": n, "value": n} for n in names], 0, mx)
    lines = "\n".join(f"{v[1]} **{v[0].split(' (')[0][2:]}**" + (" ・ pick one" if v[3] == 1 else f" ・ up to {v[3]}")
                      for k, v in ROLE_MENUS.items() if k in ["faction", "style", "weapon", "jobs", "type"])
    panel(CH["roles"], "banner_roles.png", VIOLET, [emb("Mushin Guild • Roles",
        "Customize your profile from the menus below. Change your roles anytime; Transponder Snail DMs you "
        "whenever a role is given or removed.\n\n" + lines, VIOLET, "Roles")],
        [menu(k) for k in ["faction", "style", "weapon", "jobs", "type"]])
    lines2 = "\n".join(f"{v[1]} **{v[0].split(' (')[0][2:]}**" for k, v in ROLE_MENUS.items()
                        if k in ["platform", "region", "pings"])
    post(CH["roles"], embeds=[emb("Mushin Guild • Platform, Region & Pings",
        "Pick your platform and region, and only take the pings you want notifications for.\n\n" + lines2,
        VIOLET, "Roles")], components=[menu(k) for k in ["platform", "region", "pings"]])

    # information: banner, blue Mushin embed, green RELL Seas embed
    blue = "\n".join(f"{tag(v[1])} **{v[0]}**" for v in INFO.values() if v[2] == BLUE)
    green = "\n".join(f"{tag(v[1])} **{v[0]}**" for v in INFO.values() if v[2] == GREEN)
    opts = [{"label": v[0], "value": k, "description": ("Mushin" if v[2] == BLUE else "RELL Seas"),
             **({"emoji": E_(v[1])} if E_(v[1]) else {})} for k, v in INFO.items()]
    panel(CH["info"], "banner_information.png", BLUE, [
        {"title": "Mushin Guild • Information Desk", "description": INFO_INTRO, "color": VIOLET},
        {"title": "無心 ・ Mushin", "description": blue, "color": BLUE},
        emb("RELL Seas", green, GREEN, "Information Desk")],
        [select("mushin:info", "📖 Open a section…", opts)])

    # allies / enemies
    panel(CH["allies"], "banner_allies.png", GREEN, [emb("Mushin Guild • Alliances", ALLIES_TEXT.format(quorum=rm("Quorum")),
        GREEN, "Alliances", fields=[{"name": "Allies & Friendships", "value": "・ N/A", "inline": False}])])
    panel(CH["enemies"], "banner_enemies.png", RED, [emb("Mushin Guild • Enemies", ENEMIES_TEXT.format(quorum=rm("Quorum")),
        RED, "Enemies", fields=[{"name": "Enemies", "value": "・ N/A", "inline": False}])])

    # orders
    o = emojis.get("info_orders")
    post(CH["orders"], embeds=[emb("Mushin Guild • Orders", ORDERS_TEXT.format(executive=rm("Executive")), RED, "Orders",
        **({"thumbnail": {"url": f"https://cdn.discordapp.com/emojis/{o}.png?size=128"}} if o else {}))])
    print("panels done")

if step in ("all", "icon"):
    img = "data:image/png;base64," + base64.b64encode(open(f"{PA}/server_icon.png", "rb").read()).decode()
    print("icon", bool(call("PATCH", f"/guilds/{G}", json={"icon": img})))

json.dump(LOG, open(f"{ROOT}/work/provision_errors.json", "w"), indent=1)
print("errors:", len(LOG))
