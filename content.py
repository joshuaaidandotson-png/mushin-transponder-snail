"""Shared Mushin text content (used by the bot and the one-time provisioner)."""

BLUE = 0x5B8DEF      # Mushin sections
GREEN = 0x3DDC84     # RELL Seas sections
VIOLET = 0x9B6BFF    # brand
RED = 0xE5484D

RULES_INTRO = (
    "Welcome to Mushin! We're a guild that lets players pursue their aspirations, make friends, "
    "capture dungeons and become stronger. While you're representing Mushin or inside this server, "
    "you're required to follow our guidelines and respect our players.\n\n"
    "Pick a section from the menu below to read each guideline."
)
ACK_TEXT = (
    "Once you've finished reading and understanding the rules, press **I Acknowledge** below. "
    "You'll receive {guild_role}, which unlocks the rest of the guild server."
)
JOIN_TEXT = (
    "Are you interested in joining the Mushin Guild? Our application process is pretty straightforward: "
    "press **Join Mushin Guild** below and you're in (pretty simple, right?).\n\n"
    "We don't need new players to take any test or tryout to join. To advance, you'll need to attend "
    "trainings and events and be recognized in the community. **There are ways to advance in both PvE and "
    "PvP**, so don't stress about not being good in combat. In the world of RELL Seas, everyone has their "
    "own expertise!\n\nWe hope you have fun and rank up quickly within Mushin!"
)
ALLIES_TEXT = (
    "Yo! This is where we acknowledge our alliances with other guilds, pirates and groups. "
    "If you're interested in forming an alliance with the Mushin Guild, talk to a member of {quorum}!"
)
ENEMIES_TEXT = (
    "This is where we announce enemies of Mushin. Individuals or groups listed here are on Mushin's "
    "**Kill-on-Sight** list, and players are encouraged to hunt them down! Depending on the organization "
    "or player, {quorum} may reward kills."
)
ORDERS_TEXT = (
    "Orders from {executive} and above land here. Answer them, show up, and press **Acknowledge** "
    "so leadership sees who's active. Answering orders counts toward promotions."
)

# key: (label, emoji_name, text)
RULES = {
    "conduct": ("Ⅰ. Conduct", "rule_conduct",
        "• Respect every member. No harassment, bullying, slurs, hate speech or threats.\n"
        "• Keep arguments civil. Take personal disputes to DMs or to staff.\n"
        "• Represent Mushin well in game. Never start fights in Mushin's name without an order."),
    "info": ("Ⅱ. Player Information", "rule_info",
        "• Never share anyone's personal info (real name, address, photos, accounts) without consent.\n"
        "• Never ask members for passwords, codes or Roblox account access."),
    "malicious": ("Ⅲ. Malicious Activity", "rule_malicious",
        "• No scams, phishing links, exploits, hacks or cheats, in the server or in game.\n"
        "• No fake trades or trade scams. Report scammers to staff.\n"
        "• No alt accounts to dodge punishments."),
    "content": ("Ⅳ. Content & NSFW", "rule_content",
        "• No NSFW, gore or shock content anywhere.\n"
        "• Keep content in the right channel: clips in 映・clips, trades in 商・trading."),
    "spam": ("Ⅴ. Spam, Mentions & Ads", "rule_spam",
        "• No spam, message floods, or emoji and caps walls.\n"
        "• No mass or needless pings. Use ping roles only for their purpose.\n"
        "• No advertising other servers or groups. Alliances go through 友・allies.\n"
        "• Transponder Snail moderates automatically: breaking this rule gets messages removed and timeouts."),
    "voice": ("Ⅵ. Voice Chat", "rule_voice",
        "• No ear-rape, soundboard spam or voice changers used to annoy.\n"
        "• Respect whoever is leading a raid or op in comms."),
    "admin": ("Ⅶ. Administration & Moderation", "rule_admin",
        "• Staff decisions are final. Appeal politely to Quorum.\n"
        "• Never impersonate staff or allies.\n"
        "• Punishments scale: warning → timeout → kick → ban."),
    "tos": ("Ⅷ. Roblox & Discord ToS", "rule_tos",
        "• Follow the Roblox Terms of Use and Community Standards.\n"
        "• Follow Discord's Terms of Service and Community Guidelines (13+)."),
}

INFO_INTRO = (
    "Welcome to the Mushin Guild's Information Desk! Joining a new guild can be hectic, confusing and "
    "intimidating, so we built this panel to help you around the server and the game. It's updated "
    "frequently by the President, so if you ever spot something incorrect, let someone know and it'll be "
    "fixed by the next time you check. We hope it serves you well in your adventures in the seas of RELL!"
)

# key: (label, emoji_name, color, title, text). "{leaders}" is filled live by the bot.
INFO = {
    "hall": ("Guild Hall", "info_hall", BLUE, "Guild Hall • What is Mushin?",
        "Mushin (無心, \"no-mind\") is a RELL Seas guild for players who want to grow stronger, "
        "make friends and chase their dreams on the seas.\n\n"
        "We raid, clear dungeons, train together and back each other up in fights. "
        "Every rank is earned through activity, loyalty and skill."),
    "ranks": ("Ranks & Hierarchy", "info_ranks", BLUE, "Ranks & Hierarchy",
        "**Leadership**\n{leaders}\n\n"
        "**Ladder** (lowest to highest)\n"
        "Traveler → Associate → Agent → Enforcer → Trustee → Executive → Quorum → Vice-President → President\n\n"
        "• Executives moderate the server and issue orders.\n"
        "• Quorum and above lead the guild and approve alliances.\n"
        "• Promotions come from activity, answering orders and showing up for the guild."),
    "join": ("How to Join", "info_join", BLUE, "How to Join",
        "Ⅰ. Read 規・rules and press **I Acknowledge** to unlock the server.\n"
        "Ⅱ. Press **Join Mushin Guild** in 申・apply. You start as an Associate.\n"
        "Ⅲ. Pick your roles in 選・roles.\n"
        "Ⅳ. Attend trainings and events and answer orders to rank up, in PvE or PvP."),
    "snail": ("Transponder Snail", "info_snail", BLUE, "Transponder Snail • Our Bot",
        "Transponder Snail runs the server.\n\n"
        "• **Rules & access**: the I Acknowledge button in 規・rules and Join Mushin Guild in 申・apply.\n"
        "• **Roles**: the menus in 選・roles.\n"
        "• **/ally** (Quorum+): registers an allied group and its representative in 友・allies.\n"
        "• **/kos** (Executive+): posts a Kill-on-Sight target in 敵・enemies.\n"
        "• **/order** (Executive+): issues an order to guild members in 命・orders.\n"
        "• **Auto-moderation**: removes spam, scam links, invites and mass pings, and times out repeat offenders."),
    "alliances": ("Alliances & Wars", "info_alliances", BLUE, "Alliances & Wars",
        "**Becoming an ally**: a group's leader contacts Quorum. Once approved, Quorum logs the "
        "alliance with /ally and the group's representative gets Allied Representative.\n\n"
        "**Benefits**: shared raids and bosses, backup in fights, trade priority and a direct line to leadership.\n\n"
        "**Initiation of war**: only Quorum+ declares war. Targets go up in 敵・enemies, and orders follow in 命・orders. "
        "Never start a fight in Mushin's name on your own."),
    "starter": ("Starter Guide", "info_starter", GREEN, "RELL Seas • Starter Guide",
        "• Pick a faction: Pirate, Marine, Seas Government or Revolutionary.\n"
        "• Level up on the starter islands, then sail out with a crew.\n"
        "• Build your fighting style: Devil Fruit, Haki, Rokushiki, Black Leg, Dragon Claw or Swordsman.\n"
        "• Train occupations (Doctor, Crafting, Cooking, Navigation and more) for gear and supplies.\n\n"
        "Stuck? Ping a {mentor}. They're here to help new players."),
    "fruits": ("Devil Fruits", "info_fruits", GREEN, "RELL Seas • Devil Fruits",
        "**Logia**: become an element, like fire, ice or smoke.\n"
        "**Zoan**: transform into an animal or hybrid form.\n"
        "**Paramecia**: unique powers that change your body or the world around you.\n\n"
        "Every fruit user loses the ability to swim."),
    "haki": ("Haki", "info_haki", GREEN, "RELL Seas • Haki",
        "**Haoshoku** (Conqueror's): overpower weaker enemies with sheer will.\n"
        "**Busoshoku** (Armament): harden your body to block and hit harder, even against Logia users.\n"
        "**Kenbunshoku** (Observation): sense and dodge incoming attacks."),
}

# Role menus: key -> (placeholder, emoji, [role names], max picks)
ROLE_MENUS = {
    "faction": ("派 Faction (pick one)", "⚓", ["Pirates", "Marines", "Seas Government", "Revolutionary"], 1),
    "style": ("戦 Fighting Style", "⚔️", ["Devil Fruit", "Haki", "Rokushiki", "Black Leg", "Dragon Claw", "Swordsman"], 6),
    "weapon": ("武 Weapon Class", "🗡️", ["Light Class", "Medium Class", "Heavy Class", "Ranged Class"], 4),
    "jobs": ("業 Occupations (up to 3)", "🛠️", ["Doctor", "Crafting", "Cooking", "Navigation",
                                             "Mining", "Woodcutting", "Fishing", "Thieving"], 3),
    "type": ("遊 Player Type (pick one)", "🎮", ["Casual", "Competitive", "Explorer"], 1),
    "platform": ("機 Platform", "🖥️", ["PC", "Mobile", "Console"], 3),
    "region": ("域 Region (pick one)", "🌍", ["North America", "South America", "Europe", "Asia", "Oceania", "Africa & Middle East"], 1),
    "pings": ("鈴 Pings & Mentions", "🔔", ["[🔔] Rell Updates", "[🔔] Trades & Deals", "[🔔] Raids & Bosses",
                                       "[🔔] Training Sessions", "[🔔] Events & Gamenights", "[🔔] Wars & Battles"], 6),
}


ROMAN = "ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ"
_RN_RE = __import__("re").compile("([" + ROMAN + "])\\.")


def numerals(text, lookup):
    """Swap Ⅰ. Ⅱ. … for the server's rn_1 … rn_10 custom numeral emojis. lookup(name) -> '<:name:id>' or None."""
    def sub(m):
        e = lookup(f"rn_{ROMAN.index(m.group(1)) + 1}")
        return e if e else m.group(0)
    return _RN_RE.sub(sub, text)


def split_label(label):
    """'Ⅰ. Conduct' -> ('Ⅰ', 'Conduct')"""
    if label[:1] in ROMAN and label[1:3] == ". ":
        return label[0], label[3:]
    return None, label
