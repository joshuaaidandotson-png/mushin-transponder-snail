"""Mushin [RS] text content, shared by the bot and the panel poster.

Wording comes from Joshua's drafts in each channel and the approved Rules Preview v3 (Dec 9, 2026).
"""

BLUE = 0x5B8DEF   # Mushin embeds
GREEN = 0x3DDC84  # Rell Seas embeds
VERSION = "v1.4"


def footer(kind):
    return f"Mushin • {kind} • {VERSION}"


# ───────── welcome 門 ─────────
WELCOME_TITLE = "Welcome To Mushin • 門"
WELCOME_TEXT = (
    "Welcome to the Mushin Guild! We're a community of players who strive to follow their passions, "
    "sharpen their skills, and become the best they can be across the seas of Rell. "
    "We're glad to have you aboard!\n\n"
    "**Mushin Key Access**\n\n"
    "Ⅰ. Read the guidelines in {rules}.\n\n"
    "Ⅱ. Press the **\"I Acknowledge\"** button to receive the {key}.\n\n"
    "Ⅲ. Pick your roles & classes in {roles} and check out {info} for any questions.\n\n"
    "*Thanks for joining!*\n\n"
    "*Clear your mind. Sharpen your blade.*"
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
        "Respect commanding authority. Follow the orders of the President, Vice-President, Quorum and "
        "Executives, in the server and in game. If you disagree, raise it calmly with them afterward.",
        "Respect every member. No harassment, bullying, slurs, hate speech or threats.",
        "Keep arguments civil. Take personal disputes to DMs or to staff.",
        "Represent Mushin well in game. Don't start fights in Mushin's name without an order.",
        "Don't impersonate staff, allies or other players.",
    ]),
    "content": ("Content & NSFW", "Ⅱ. CONTENT & NSFW", [
        "No NSFW, gore or shocking content anywhere, including profiles, names and statuses.",
        "Keep content in the channel it belongs in.",
        "No hateful or offensive memes, images, links or nicknames.",
        "No suspicious links, IP grabbers, scams or unknown file downloads.",
        "Never share anyone's personal info, photos or private messages without their consent.",
    ]),
    "spam": ("Spam, Mentions & Ads", "Ⅲ. SPAM, MENTIONS & ADS", [
        "No spam, message floods, or emoji or caps walls.",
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
        "No ban evasion with alt accounts. Report exploiters and scammers to an Executive with proof.",
    ]),
}
ACK_TITLE = "Mushin's Rule Acknowledgment • 規"
ACK_TEXT = ("Once you've read and understood the rules, press **I Acknowledge** below. "
            "You'll get {key} and unlock the rest of the server.")

# ───────── apply 申 ─────────
APPLY_TITLE = "Interested In Joining Mushin? • 申"
APPLY_TEXT = (
    "Are you interested in joining Mushin? We have much to offer once you become an {associate}! "
    "To join our guild, simply press the **\"Join Mushin\"** button to gain the role!\n\n"
    "We do not require {associate}s to partake in any test or tryout to join Mushin. In order to advance "
    "in rank, you will need to participate in trainings and events, and be recognized by the community.\n\n"
    "**There are ways to advance through the ranks in both PvE & PvP**, and everyone has their own "
    "expertise that Mushin values.\n\n"
    "We hope you consider joining us!"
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
INFO_TEXT = (
    "Welcome to Mushin's Information center. We know joining a new guild can be confusing and intimidating, "
    "so we created this basic FAQ to help you navigate through our guild and Rell Seas! Hopefully this will "
    "give you great insight into our guild and the seas of Rell!"
)
# key: (button label, color, section title, bullets). {leaders} and {mentor} are filled live by the bot.
INFO = {
    "hall": ("Guild Hall", BLUE, "GUILD HALL • WHAT IS MUSHIN?", [
        "Mushin (無心, \"no-mind\") is a Rell Seas guild for players who want to grow stronger, make friends "
        "and chase their dreams on the seas.",
        "We raid, clear dungeons, train together and back each other up in fights.",
        "Every rank is earned through activity, loyalty and skill.",
    ]),
    "ranks": ("Ranks & Hierarchy", BLUE, "RANKS & HIERARCHY", [
        "**Leadership**\n{leaders}",
        "**Ladder** (lowest to highest): Traveler → Associate → Agent → Enforcer → Trustee → Executive → "
        "Quorum → Vice-President → President",
        "Executives moderate the server. Trustees and above assign missions.",
        "Quorum and above lead the guild and approve alliances.",
        "Promotions come from activity, completing missions and showing up for the guild.",
    ]),
    "join": ("How to Join", BLUE, "HOW TO JOIN", [
        "Read 規・rules and press **I Acknowledge** to get Mushin Key and unlock the server.",
        "Press **Join Mushin** in 申・apply. You start as an Associate.",
        "Pick your roles in 選・roles.",
        "Attend trainings and events and complete missions to rank up, in PvE or PvP.",
    ]),
    "snail": ("Transponder Snail", BLUE, "TRANSPONDER SNAIL • OUR BOT", [
        "**Rules & access**: the I Acknowledge button in 規・rules and the Join Mushin button in 申・apply.",
        "**Roles**: the buttons in 選・roles.",
        "**/commands**: every command you can use. **/mastery**: each occupation's mastery role and its holders.",
        "**/info** (Traveler+): your Mushin card: rank, Authority, Roblox and roles.",
        "**/support** sos (members) or asos (allied representatives): call for backup.",
        "**/mission** (Trustee+), **/bounty** (Trustee+), **/contract** (Quorum+), **/rank** and **/role** (Executive+).",
        "**/event** and **/giveaway** (Trustee+ or Events Coordinator).",
        "**Auto-moderation**: removes spam, scam links, invites and mass pings, and times out repeat offenders.",
    ]),
    "alliances": ("Alliances & Wars", BLUE, "ALLIANCES & WARS", [
        "**Becoming an ally**: a group's leader contacts Quorum. Once approved, Quorum logs the alliance with "
        "/contract and the group's representatives get Allied Representative.",
        "**Benefits**: shared raids and bosses, backup in fights, trade priority and a direct line to leadership.",
        "**Initiation of war**: only Quorum+ declares war. Targets go up in 敵・enemies, and missions follow in "
        "命・missions. Never start a fight in Mushin's name on your own.",
    ]),
    "starter": ("Starter Guide", GREEN, "Rell Seas • STARTER GUIDE", [
        "Pick a faction: Pirate, Marine, Seas Government or Revolutionary.",
        "Level up on the starter islands, then sail out with a crew.",
        "Build your fighting style: Devil Fruit, Haki, Rokushiki, Black Leg, Dragon Claw or Swordsman.",
        "Train occupations (Doctor, Crafting, Cooking, Navigation, Shipwright and more) for gear and supplies.",
        "Stuck? Ask a {mentor}. They're here to help new players.",
    ]),
    "fruits": ("Devil Fruits", GREEN, "Rell Seas • DEVIL FRUITS", [
        "**Logia**: become an element, like fire, ice or smoke.",
        "**Zoan**: transform into an animal or hybrid form.",
        "**Paramecia**: unique powers that change your body or the world around you.",
        "Every fruit user loses the ability to swim.",
    ]),
    "haki": ("Haki", GREEN, "Rell Seas • HAKI", [
        "**Haoshoku** (Conqueror's): overpower weaker enemies with sheer will.",
        "**Busoshoku** (Armament): harden your body to block and hit harder, even against Logia users.",
        "**Kenbunshoku** (Observation): sense and dodge incoming attacks.",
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
