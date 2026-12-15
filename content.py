"""Mushin [RS] text content, shared by the bot and the panel poster.

Wording comes from Joshua's drafts in each channel and the approved Rules Preview v3 (Dec 9, 2026).
"""

# v1.5 revision 2: Mushin embeds use the server icon's hue (250°, measured Dec 13, 2026 from the guild icon: the
# icon's bright indigo #7158EB). Discord buttons can't take a colour; blurple is the nearest button style to it.
MUSHIN = 0x7158EB
BLUE = MUSHIN     # Mushin embeds (kept under the old name so every embed picks it up)
DIVINE = 0xF47FFF  # Divine General (the Server Booster role) colour as read Dec 13, 2026; the bot reads it live
GREEN = 0x3DDC84  # Rell Seas embeds
VERSION = "v1.8"
MOTTO = "Clear Your Mind, Sharpen Your Blade."


def footer(kind):
    return f"Mushin • {kind} • {VERSION}"


# ───────── welcome 門 ─────────
WELCOME_TITLE = "Welcome To Mushin • 門"
WELCOME_TEXT = (
    "Welcome to the Mushin Empire! We're a community of players who strive to follow their passions, "
    "sharpen their skills, and become the best they can be across the seas of Rell. "
    "We're glad to have you aboard!\n\n"
    "**Mushin Key Access**\n\n"
    "Ⅰ. Read the guidelines in {rules}.\n\n"
    "Ⅱ. Press the **\"I Acknowledge\"** button to receive the {key}.\n\n"
    "Ⅲ. Pick your roles & classes in {roles} and check out {info} for any questions.\n\n"
    "*Thanks for joining!*\n\n"
    f"*{MOTTO}*"
)

# ───────── rules 規 ─────────
RULES_TITLE = "Mushin's Rules & Guidelines • 規"
RULES_AUTHOR = "Mushin's Rules & Guidelines"
RULES_TEXT = (
    "Welcome to Mushin! We're a guild where players chase their aspirations, make friends, conquer "
    "dungeons and grow stronger together. While you're in this server or representing Mushin in Rell Seas, "
    "you follow these guidelines and respect every player. Tap a section below to read it.\n\n"
    "*Questions? Contact an {executive} for clarification.*"
)
# key: (button label, section title, bullets)
RULES = {
    "conduct": ("Conduct & Behavior", "Ⅰ. CONDUCT & BEHAVIOR", [
        "Use common sense. If something feels wrong to post or do, don't. A missing rule isn't permission.",
        "Respect commanding authority. Follow the orders of the Emperor, Duke, Quorum and "
        "Paladins, and of your District Shogun within your district, in the server and in game. If you disagree, raise it calmly with them afterward.",
        "Respect every member. No harassment, bullying or threats.",
        "Keep arguments civil. Take personal disputes to DMs or to staff.",
        "Represent Mushin well in game. Don't start fights in Mushin's name without an order.",
        "Don't impersonate staff, allies or other players.",
    ]),
    "content": ("Content & NSFW", "Ⅱ. CONTENT & NSFW", [
        "No NSFW, gore or shocking content anywhere, including profiles, names and statuses.",
        "Keep content in the channel it belongs in.",
        "No suspicious links, IP grabbers, scams or unknown file downloads.",
        "Never share anyone's personal info, photos or private messages without their consent.",
    ]),
    "spam": ("Spam, Mentions & Ads", "Ⅲ. SPAM, MENTIONS & ADS", [
        "No spam, message floods or caps walls.",
        "No mass or unneeded pings. Use ping roles only for their purpose.",
        "No advertising other servers or groups, in channels or members' DMs, without Quorum approval.",
        "Don't ping staff for things that aren't urgent. Use <#1579775536908210186>.",
        "Bot commands go in <#1571648539971297393>.",
    ]),
    "voice": ("Voice Chat", "Ⅳ. VOICE CHAT", [
        "No ear-rape, soundboard spam, or voice changers used to annoy.",
        "Follow whoever is leading a raid or op in comms.",
        "Keep callouts clear during raids, and mute if you have background noise.",
        "No recording or streaming others without their consent.",
        "Every text rule applies in voice too.",
    ]),
    "tos": ("Roblox & Discord ToS", "Ⅴ. ROBLOX & DISCORD TOS", [
        "Follow the Roblox Terms of Use and Community Standards.",
        "Follow Discord's Terms of Service and Community Guidelines. You must be 13+.",
        "No exploits, hacks, macros or auto-clickers in Rell Seas.",
        "No real-money trading, account selling, or scamming in trades.",
        "No ban evasion with alt accounts. Report exploiters and scammers to a Paladin with proof.",
    ]),
}
ACK_TITLE = "Mushin's Rule Acknowledgment • 規"
ACK_TEXT = ("Once you've read and understood the rules, press **I Acknowledge** below. "
            "You'll get {key} and unlock the rest of the server.")

# ───────── apply 申 ─────────
APPLY_TITLE = "Interested In Joining Mushin? • 申"
# v1.5: Join Mushin sends a join request. The same three questions are asked everywhere joining is described
# (the DMs, this panel, /verify, /mushin commands): keep them in one place.
# Revision 3 (Joshua, Dec 13 5:08 PM): the questions come by DM again; DMs closed = a private note to turn them on.
JOIN_QUESTIONS = (  # (numeral, question, short label)
    ("Ⅰ", "Are you part of any other crew or organization?", "Part of another crew or organization?"),
    ("Ⅱ", "Why do you want to join Mushin?", "Why do you want to join Mushin?"),
    ("Ⅲ", "How can you help Mushin grow?", "How can you help Mushin grow?"),
)
JOIN_QUESTION_LINES = "\n\n".join(f"{n}. {q}" for n, q, _ in JOIN_QUESTIONS)
# Revision 3: the one rank-up wording, used everywhere ranking up is described (apply panel, Info, /mushin commands)
RANK_UP_TITLE = "Ranking Up • 階"
RANK_UP_TEXT = ("To rank up, prove your strength against higher ranks, take part in events, stay active in Mushin, "
                "and demonstrate your occupational expertise.")
APPLY_TEXT = (
    "**How to Join • 門**\n\n"
    "Press **Join Mushin** below to request to join. Transponder Snail will message you three questions by DM, so "
    "turn on Direct Messages from server members first:\n\n"
    + JOIN_QUESTION_LINES + "\n\n"
    "Quorum+ review every request, and you'll get the result by DM. Once approved, you begin as a {associate}.\n\n"
    f"**{RANK_UP_TITLE}**\n\n"
    + RANK_UP_TEXT
)

# ───────── roles 選 ─────────
ROLES_TITLE = "Mushin's Roles • 選"
ROLES_TEXT = "Customize your Mushin profile with the selections below! Change your roles at any point!"
# key: (button label, divider label the roles sit under, max picks; 0 = no limit)
ROLE_CATS = {
    "jobs": ("Occupations", "業・Occupations", 3),
    "faction": ("Factions", "派・Factions", 1),
    "style": ("Fighting Style", "戦・Fighting Style", 0),
    "weapon": ("Weapon Class", "武・Weapon Class", 0),
    "pings": ("Pings & Mentions", "鈴・Pings", 0),
    "type": ("Player Type", "遊・Player Type", 1),
    "platform": ("Platform", "機・Platform", 0),
    "region": ("Region", "域・Region", 1),
}

# ───────── information 報 ─────────
INFO_TITLE = "Mushin's Information • 報"
INFO_AUTHOR = "Mushin Information"
INFO_TEXT = "Welcome to Mushin’s Information center. Explore the Empire, its ranks, and its alliances."
# Information panels: unreleased areas are explicit placeholders.
INFO = {
    "hall": ("Mushin Information", BLUE, "Mushin's Information • 報", [
        f'Welcome to Mushin. “{MOTTO}”',
        "Founded on December 9, 2026, Mushin is a laid-back yet competitive PvE and PvP Rell Seas empire. "
        "We help members grow, master fruit or weapon builds, clear dungeons and take on rival crews.",
        "**Mushin overview**\nNeutral & Detached. Open recruitment and community hangout.",
        "**What we offer**\nStructured hierarchy, organized events, strategic alliances and an active community.",
        "**Mushin values**\nLoyalty and respect, dedication, and discipline.",
        "Ready to set sail? Head to <#1571648274983682068> to join as {Page}.",
    ]),
    "ranks": ("Ranks & Hierarchy", BLUE, "Mushin's Ranks & Hierarchy • 階", [
        "Mushin's main hierarchy takes precedence over specialized roles.",
        "**I. The Sovereignty**\n{Emperor} • Founder and head of Mushin.\n{Duke} • Second-in-command.\n"
        "{Quorum} • The governing council.",
        "**II. The Dukedom**\n{Paladin} • Senior operations and rank progression.\n"
        "{Vanguard} • Veterans who assist Paladins.",
        "**III. The Kingdom**\n{Knight} • Experienced members who mentor others.\n"
        "{Squire} • Members who have completed Sensei-led training.\n{Page} • Starting rank.",
        "**Sub-Ranks & Specialized Roles**\n{[+] Mushin Administrator} • Sovereignty bot tools.\n"
        "{[+] Mushin Moderator} • Dukedom moderation tools, without Ban, Unban, Purge or Sticky. "
        "Neither role grants Discord permissions.\n{Chief Financial Officer} • Mushin's finances.\n"
        "**District Shoguns** • Lead their own districts.\n{Sensei} • Trains Pages.",
        "Ready to climb the ranks? Start in <#1571648274983682068>.",
    ]),
    "alliances": ("Alliances & Wars", BLUE, "Mushin's Alliances & Wars • 盟", [
        "Check this panel for official information on Mushin’s alliances and conflicts. This section is still under development.",
        "N/A",
    ]),
}

# ───────── allies 友 / enemies 敵 ─────────
ALLIES_TITLE = "Mushin's Alliances • 友"
ALLIES_TEXT = (
    "Welcome to our alliance forum! This is how our guild recognizes other organizations as alliances in "
    "which agreements are made upon both organizations!\n\n"
    "Interested in becoming one of our allies? Talk to a member of the {quorum}!"
)
ALLIES_LIST = "Allies & Friendships"
ENEMIES_TITLE = "Mushin's Enemies • 敵"
ENEMIES_TEXT = (
    "Welcome to our enemy forum! This is how our guild recognizes other organizations as enemies to Mushin, "
    "in which a Kill on Sight order has been placed upon them. Players are encouraged to hunt them down.\n\n"
    "**Some individuals may have a bounty on their head, which a member of the {quorum} may reward for "
    "proof of kill.**"
)
ENEMIES_LIST = "Enemies"


def bullets(lines):
    return "\n\n".join(f"• {l}" for l in lines)

COMING_SOON = "*Coming Soon*"

# ───────── missions 命 (v1.4 info panel, posted once by post_mission_panel.py after approval) ─────────
MISSIONS_TITLE = "Mushin's Mission Board • 命"
MISSIONS_TEXT = (
    "Welcome to the Mushin Mission Board! In this channel, you will be assigned missions by your superiors! "
    "This is a quick and easy way to become recognized by Executives+ in Mushin and rank up. Some Missions might "
    "be easy and some might be difficult. The only thing we ask for is effort! Good luck!"
)

# ───────── join requests 申 (v1.5, revision 3: questions and result by DM) ─────────
JOIN_REQUEST_TITLE = "Mushin's Join Request • 申"
JOIN_DM_INTRO = ("Thanks for pressing **Join Mushin**! Answer these three questions here, one message each. "
                 "Quorum+ review every request, and you'll get the result here. Once approved, you begin as an "
                 "Associate.")
JOIN_CHECK_DMS = ("Check your DMs: I sent you three questions. Answer them there and your request goes to Quorum+.")
JOIN_DMS_CLOSED = ("I couldn't message you. Turn on **Direct Messages** from server members (server name → Privacy "
                   "Settings), then press **Join Mushin** again.")
JOIN_ANSWERING = "You're already answering the join questions. Check your DMs from Transponder Snail."
JOIN_SENT = "Your request to join Mushin was sent to Quorum+ for review. I'll message you here once it's decided."
JOIN_TIMEOUT = ("You didn't answer in time, so your request wasn't sent. Press **Join Mushin** in 申・apply to "
                "start again.")
JOIN_PENDING = "Your request to join Mushin is waiting for Quorum+ review. I'll message you once it's decided."
JOIN_APPROVED = "Your request to join Mushin was **approved**. Welcome aboard! You begin as an Associate."
JOIN_DENIED = "Your request to join Mushin was **not approved this time**."
# the welcome announced in 議・guild-hall when a request is approved
GUILD_WELCOME_TITLE = "Mushin's New Page • 門"
GUILD_WELCOME_TEXT = ("Please welcome {member} to Mushin! They begin as a {associate}.\n\n"
                      f"*{MOTTO}*")

# Preview only: public announcement is a separate, approval-gated action.
ANNOUNCEMENT_TITLE = "Mushin Empire • 告"
ANNOUNCEMENT_PREVIEW = (f"*{MOTTO}*\n\nFind your way with **/mushin**. The directory points to Apply, "
                        "Information, Announcements, Rules and Lounge. Management buttons only show "
                        "the tools available to your role. For internal backup, Page and above can use **/support sos**.")
