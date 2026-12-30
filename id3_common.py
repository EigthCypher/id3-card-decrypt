#!/usr/bin/env python3
"""Shared constants and utilities for Initial D Ver.3 card tools.

This module centralises all lookup tables, card-format constants, and
helper functions used by the decode / encode / export / reset scripts
so that nothing is duplicated across files.

How a card is handled, end to end:
    card file (215 or 207 bytes)
      -> load_card_body()      strip the serial-line wrapper if present
      -> id3_cipher            decrypt -> 195 bytes of "plaintext"
      -> field helpers below   pull numbers out of the plaintext
    and in reverse for writing: set fields -> encrypt_card() ->
    wrap_protocol_frame().

Reading the layout below:  most fields are packed into 32-bit "words"
(4 bytes, lowest byte first).  "0xB0 bits 12-21" means: read the 4 bytes
at 0xB0 as one number, shift it right 12 places, keep the low 10 bits.
get_field() does exactly that.

Card data layout (195-byte decrypted buffer; "word" = little-endian u32).
Names in quotes are the game's own, from its debug card dump; the bits
that feed each one come from the game's card parser (ROM 0x0c1aaa20).
    0x00-0x03   "Points" (whole word)
    0x04-0x08   Player name (5 bytes, characters: NAME_CHARS, 0xDC = blank)
    0x09-0x10   Rival record (8 bytes, 2 bits/NPC, 31 NPCs; see NPC_STATUS)
    0x11-0x13   never read by the game (zero on every test card)
    0x14-0xA3   Time-attack bitstream -- see id3_timeattack.py
    0xA4        Bunta levels: 8 x 4 bits, courses 0-7 in order
                ("b_lv_ez/nm/hd/df/vh/uh/sy/tu")
    0xA8        "conqPrt" areas beaten (bits 0-8), "objeye" (9),
                "color" (10-12), "partsCrs" (13-15), "partsSeq" (16-21),
                "key" key number (22-31)
    0xAC        isNight for TA slots 0-23 (bits 0-23), "carMdlID" (24-29),
                "unusable" (30), "tunecomp" (31)
    0xB0        "maintcomp" (0), "lcl_ver" (1-3), "ero" (4), "vs_exp" (5-11),
                "win" (12-21), "lose" (22-31)
    0xB4        "level" (0-6), "win_cont" (7-13), "isManual" (14),
                "wheelcnt" (15-16), "bgm" (17-18), "bgm_num" (19-22),
                "navi" (23-24), "steering" (25-28), "timedisp" (29),
                "forceend" (30), "tunedoff" (31)
    0xB8        tuning parts 0-7 (3 bits each), part 9 (24-26),
                "dr_level" = racer level (27-31)
    0xBC        "vslv_max" (0-4), "use_tbl" (5-7), tuning part 10 (8-9),
                "useNum" plays remaining (10-16), tuning part 8 (17-22),
                "round" (23-26, capped at 7), "wheelid" (27-31)
    0xC0-0xC1   isNight for TA slots 24-35 (bits 0-11)
    0xC2        "reserved", always 0. In the game it is 16 bits and the record
                199 bytes, but the card has room for 195: the rest is lost.
"""

import os, struct, sys

# ─── library API (see API.md) ─────────────────────────────────────────

# Version of the library contract in API.md. It goes up only when something
# API.md promises changes in a way that can break a program importing these
# modules (a removed or renamed function or key, a changed meaning). Adding
# functions or keys does not change it. Release tags are v<API_VERSION>.<n>.
API_VERSION = 2

# Files a program needs at run time. They use only the standard library and
# each other. Everything else in this repository (command-line tools, tests,
# analysis/, test_cards/) is development material and need not be shipped.
RUNTIME_MODULES = (
    "id3_common.py", "id3_cipher.py", "id3_timeattack.py",
    "card_to_json.py", "card_export.py", "json_to_card.py",
)

# ─── paths ────────────────────────────────────────────────────────────

SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
# Test cards used by the batch tools: test_cards/ next to these scripts, or
# wherever $ID3_TEST_CARDS points.
TEST_CARDS_DIR = os.environ.get("ID3_TEST_CARDS", os.path.join(SCRIPT_DIR, "test_cards"))

# ─── card sizes ───────────────────────────────────────────────────────

PLAINTEXT_LEN = 195      # decrypted save data
BODY_LEN      = 207      # encrypted: seed + save data + "SEGABHR3" marker
FRAME_LEN     = 215      # body as sent over the serial line

# ─── game constants ───────────────────────────────────────────────────

# Course names by the game's course number 0-8.  Source: the course-map
# name array the game builds and indexes by its current-course variable
# (ROM 0x0c18adf6; game state 0x0c31c99c + 4).  Course 8 reuses Akina's map
# and section weights: it is Akina in the snow.
COURSE_NAMES = [
    "Myogi", "Usui", "Akagi", "Akina", "Happogahara",
    "Irohazaka", "Shomaru", "Tsuchisaka", "Akina Snow",
]

# What direction 0/1 means on each course.  Courses use different pairs
# (downhill/uphill, inbound/outbound, clockwise/counterclockwise), and the
# names are drawn as images in-game. Which image goes with which course and
# direction is in the ROM (0x0c2fc994, two words per course: 0/1 for Myogi and
# Usui, 2/3 for Akagi, Akina and Akina Snow, 4/5 for Happogahara, Shomaru and
# Tsuchisaka, 2/6 for Irohazaka). The runs below fix what 0, 2 and 4 say, so
# every course is certain. Image 6 is "REVERSE", used only by Irohazaka.
#   Akagi: dir0 = downhill (GRIFF's confirmed Akagi downhill time is dir0).
#   Myogi, Usui: dir0 = counterclockwise; Shomaru: dir0 = outbound.
#   Confirmed by runs the user made on a fresh card (LILY, 2026-11-22):
#   Myogi CCW, Usui CCW, Shomaru outbound all landed in dir0.
COURSE_DIRECTIONS = {
    0: ("counterclockwise", "clockwise"),    # Myogi (confirmed)
    1: ("counterclockwise", "clockwise"),    # Usui (confirmed)
    2: ("downhill", "uphill"),     # Akagi (confirmed)
    3: ("downhill", "uphill"),     # Akina
    4: ("outbound", "inbound"),    # Happogahara
    5: ("downhill", "reverse"),    # Irohazaka
    6: ("outbound", "inbound"),    # Shomaru (confirmed)
    7: ("outbound", "inbound"),    # Tsuchisaka
    8: ("downhill", "uphill"),     # Akina Snow
}


def direction_name(course, direction):
    """Readable name for direction 0/1 on a course, e.g. (2, 0) -> "downhill"."""
    labels = COURSE_DIRECTIONS.get(course)
    return labels[direction] if labels else f"dir{direction}"


# Time-attack "variant" bit = weather.  A debug routine loops it 0..1 and
# labels the passes "DRY" and "RAIN" (ROM 0x0c16775a).
WEATHER_NAMES = ("dry", "wet")

# Areas-beaten bits (word 0xA8 bits 0-8) use the same course numbering
# (decoder ROM 0x0c1aaa20, area = course in rival_all_beaten_in_area).
AREA_NAMES = COURSE_NAMES


# Simple bit fields: name -> (word offset, first bit, bit count).
# (Areas beaten, "conqPrt", word 0xA8 bits 0-8, is handled separately as a
# readable per-course dict.)
# Both card_to_json (decode) and json_to_card (encode) use this table, so a
# field only has to be described once.  Names in quotes in the comments are
# the game's own, from its debug card dump (ROM strings 0x0c28a048+);
# their bit positions come from the card parser at ROM 0x0c1aadca.
WORD_FIELDS = {
    "points":          (0x00, 0, 32),   # "Points"
    # Meanings below are from code and screen textures; FIELD_MAP.md has the
    # evidence and a confidence for each.
    "objeye":          (0xA8, 9, 1),    # "objeye", camera view (VIEW button): 0 = driver's view, 1 = behind the car
    "color":           (0xA8, 10, 3),   # "color", body colour on the colour-select screen (0-4)
    "parts_crs":       (0xA8, 13, 3),   # "partsCrs", customization option: NORMAL or OPTION A-D ("ShopNum")
    "parts_seq":       (0xA8, 16, 6),   # "partsSeq", step reached in that option, then maintenance steps
    "key_number":      (0xA8, 22, 10),  # "key", 3-digit key number printed on the card
    "unusable":        (0xAC, 30, 1),   # "unusable", old card that has been replaced by a new one; the game refuses it
    "tune_comp":       (0xAC, 31, 1),   # "tunecomp", "CUSTOMIZATION COMPLETE!!"
    "maint_comp":      (0xB0, 0, 1),    # "maintcomp", every maintenance step done
    "lcl_ver":         (0xB0, 1, 3),    # "lcl_ver", colour revision, always 1 in Ver.3 (0 is read as 1), see FIELD_MAP.md
    "ero":             (0xB0, 4, 1),    # "ero", the player entered a rude name and the game replaced it with SEGA
    "vs_exp":          (0xB0, 5, 7),    # "vs_exp", versus experience 0-99 (over 99: level up)
    "win":             (0xB0, 12, 10),  # "win", versus wins (capped at 999)
    "lose":            (0xB0, 22, 10),  # "lose", versus losses (capped at 999)
    "level":           (0xB4, 0, 7),    # "level", BATTLE LEVEL (versus level, 0-99)
    "win_cont":        (0xB4, 7, 7),    # "win_cont", consecutive versus wins (reset by a loss, capped at 99)
    "is_manual":       (0xB4, 14, 1),   # "isManual", transmission: 1 = MT, 0 = AT
    "wheel_cnt":       (0xB4, 15, 2),   # "wheelcnt", races since the last wheel offer (0-2)
    "bgm":             (0xB4, 17, 2),   # "bgm", BGM option: 0 = ON, 1 = OFF, 2 = FIX (always play bgm_num)
    "bgm_num":         (0xB4, 19, 4),   # "bgm_num", song last picked: 0-10, 11 = no music
    "navi":            (0xB4, 23, 2),   # "navi", NAVIGATION WINDOW: 0 = ON, 1 = OFF, 2 = PAPER CUP
    "steering":        (0xB4, 25, 4),   # "steering", STEERING (LOOSE-STIFF) 1-9, stored as setting - 1 (4 = the usual 5)
    "time_disp":       (0xB4, 29, 1),   # "timedisp", TIME DISPLAY: 0 = NORMAL, 1 = SIMPLE
    "force_end":       (0xB4, 30, 1),   # "forceend", FORCED QUIT: 0 = off, 1 = on
    "tuned_off":       (0xB4, 31, 1),   # "tunedoff", never used: every Ver.2 and Ver.3 program only copies it
    "dr_level":        (0xB8, 27, 5),   # "dr_level" = racer level (0-31) = stars printed on the card
    "vslv_max":        (0xBC, 0, 5),    # "vslv_max", highest versus level reached (capped at 30)
    "use_tbl":         (0xBC, 5, 3),    # "use_tbl", table of section shares used for the times; always 1
    "plays_remaining": (0xBC, 10, 7),   # "useNum", plays left until the NEXT INSPECTION (card renewal)
    "round":           (0xBC, 23, 4),   # "round", Legend of the Street loops completed (capped at 7)
    "wheel_id":        (0xBC, 27, 5),   # "wheelid", entry in the car's wheel list that is offered, or was fitted last
}


def get_field(data, name):
    """Read one WORD_FIELDS field from the plaintext.

    e.g. "win" = (0xB0, 12, 10): take the word at 0xB0, shift right 12,
    keep the low 10 bits ((1 << 10) - 1 = 0x3FF is ten 1-bits).
    """
    off, shift, bits = WORD_FIELDS[name]
    return (le_word(data, off) >> shift) & ((1 << bits) - 1)


def set_field(buf, name, value):
    """Write one WORD_FIELDS field into a plaintext bytearray.

    Only that field's bits change: the field's old bits are cleared with a
    mask, then the new value is shifted into place.  A value that doesn't
    fit the field raises ValueError (rather than being silently cut down).
    """
    off, shift, bits = WORD_FIELDS[name]
    value = check_uint(value, bits, name)
    mask = ((1 << bits) - 1) << shift          # 1s exactly where the field lives
    set_le_word(buf, off, (le_word(buf, off) & ~mask) | (value << shift))


def check_uint(value, bits, what):
    """Return value as an int if it is a whole number that fits in `bits`
    bits (0 .. 2**bits - 1); otherwise raise ValueError naming `what`.

    Booleans are accepted as 0/1 (the JSON stores some flags as true/false).
    """
    if isinstance(value, bool):
        value = int(value)
    if not isinstance(value, int):
        raise ValueError(f"{what}: expected a whole number, got {value!r}")
    if not 0 <= value < (1 << bits):
        raise ValueError(f"{what}: {value} is out of range (0-{(1 << bits) - 1})")
    return value


# Car model index → display name, copied from the ROM table at 0x0c25fa38
# (35 entries).  The ROM draws Roman numerals as an escape glyph,
# ESC 'g' <n>, where n - 2 is the numeral: CIVIC SiR-II (n=4), RX-7 ∞III
# (n=5) and EVO. VI T.M.EDITION (n=8) are the real model names that fix this.
# The numerals are spelled out in ASCII here.  The ∞ of RX-7 ∞III (Shift-JIS
# 0x8187 in the ROM) is kept as the Unicode character, so this table is not
# pure ASCII: the tools write text as UTF-8 (see utf8_stdio).
# #10/#11 read "[S14_1]"/"[S14_2]" in this table: placeholders for the
# Japanese ROM's 前/後 (early/late S14).  They use the names the export
# ROM gives them in its other car lists (0x0c26f6c0, 0x0c28aa80) instead:
# "Q's [S14]" and "K's AERO [S14]".
# Everything else is the ROM text as-is, including its spacing.
CAR_MODELS = {
    0:  "TRUENO GT-APEX",          1:  "LEVIN GT-APEX",
    2:  "LEVIN SR",                3:  "MR2 G-Limited",
    4:  "MR-S S EDITION",          5:  "ALTEZZA RS-200",
    6:  "CELICA GT-FOUR",          7:  "SKYLINE GT-R [R32]",
    8:  "SKYLINE GT-R [R34]",      9:  "SILVIA K's [S13]",
    10: "SILVIA Q's [S14]",        11: "SILVIA K's AERO [S14]",
    12: "SILVIA spec-R[S15]",      13: "180SX TYPE X",
    14: "SILEIGHTY",               15: "CIVIC TYPE R [EK9]",
    16: "CIVIC SiR-II [EG6]",      17: "INTEGRA TYPE R",
    18: "S2000",                   19: "EVOLUTION III",
    20: "EVOLUTION IV",            21: "EVOLUTION VII",
    22: "RX-7 Type R[FD3S]",       23: "RX-7 SPIRIT R",
    24: "RX-7 ∞III [FC3S]",        25: "ROADSTER Ssp[NA6C]",
    26: "ROADSTER RS [NB8C]",      27: "WRX STi [GC8]",
    28: "WRX STi [GDB]",           29: "WRX Type R",
    30: "CAPPUCCINO",              31: "SKYLINE 25GT TURBO [ER34]",
    32: "EVOLUTION V",             33: "EVO. VI T.M.EDITION",
    34: "RX-8 [SE3P]",
}

# Car index → manufacturer string (from ROM table at 0x0c25fd18).  The
# index into that table comes from ROM 0x0c133de0: ranges for cars 0-30,
# then a jump table for 31-34 (NISSAN, MITSUBISHI x2, MAZDA).
CAR_MANUFACTURER = {}
for _i in range(0, 7):   CAR_MANUFACTURER[_i] = "TOYOTA"
for _i in range(7, 15):  CAR_MANUFACTURER[_i] = "NISSAN"
for _i in range(15, 19): CAR_MANUFACTURER[_i] = "Honda"
for _i in range(19, 22): CAR_MANUFACTURER[_i] = "MITSUBISHI LANCER"
for _i in range(22, 27): CAR_MANUFACTURER[_i] = "MAZDA"
for _i in range(27, 30): CAR_MANUFACTURER[_i] = "SUBARU  IMPREZA"
CAR_MANUFACTURER[30] = "SUZUKI"
CAR_MANUFACTURER[31] = "NISSAN"
CAR_MANUFACTURER[32] = CAR_MANUFACTURER[33] = "MITSUBISHI LANCER"
CAR_MANUFACTURER[34] = "MAZDA"

# Tuning part names, in the order of card_to_json.decode_tuning's 11 slots
# (game debug-dump labels; the expansions in brackets are guesses).
TUNING_PARTS = [
    # Confirmed from the game's tuning messages (per-car tables at ROM
    # 0x0c30ecd0).  Each value counts upgrades of that slot (0 = stock).
    "fsp",   # front spoiler (some cars: fog lamps, aero set, full fender kit)
    "bon",   # hood / carbon hood / aero hood (some cars: hardtop, intercooler scoop)
    "mir",   # mirrors
    "sid",   # side skirt (some cars: over fender)
    "bmp",   # rear bumper (some cars: carbon trunk, mud guard)
    "rsp",   # rear spoiler
    "muf",   # muffler
    "whl",   # wheels
    "pow",   # engine STEP1-5, then 6-63 maintenance steps ("PK_POWER"). 6 bits.
             # Also adds top speed in the race: +0.3 km/h per STEP (1-5),
             # +0.03 per maintenance step (table 0x0c28866c).
    "stk",   # sticker (team stickers, smoke film)
    "e1e2",  # "e1, e2" ("PK_OTHER"): bit 0 = the special last engine step of some
             # cars is fitted, bit 1 = never set by any Ver.2 or Ver.3 program
]

# The eight 4-bit Bunta levels in word 0xA4 (stored at RAM 0x0c31cdd4), one
# per course in course order.  The game's Ver.3 dump (ROM 0x0c1ac680) calls
# them b_lv_ez/nm/hd/df/vh/uh/sy/tu, its internal course codes.  Akina Snow
# has none.  (Until API 1 these names started at Akagi: the four names of the
# Ver.2 dump were taken for the first four slots.)
BUNTA_LEVEL_NAMES = COURSE_NAMES[:8]

# Car index → card-print background image filename.  Cars not listed get
# card<N>.png chosen from the index (see card_export.extract_fields).
CARD_IMAGE = {
    22: "card4.png", 23: "card5.png", 24: "card7.png",
    27: "card8.png",
}

def known_cards():
    """(card_id, path) for every card file in TEST_CARDS_DIR (and its id3/)."""
    out = []
    for d in (TEST_CARDS_DIR, os.path.join(TEST_CARDS_DIR, "id3")):
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            p = os.path.join(d, f)
            if f.startswith("card_") and "." not in f and os.path.isfile(p):
                out.append((f, p))
    return out

# NPC status codes stored as 2-bit values in the card (bytes 0x09-0x10,
# 4 NPCs per byte, lowest bits first).  The 31 NPCs are listed by name in
# the ROM at 0x0c26f59c, in flag order (NPC_NAMES).  From the game's card
# encoder (ROM 0x0c1aa4ec) the values mean:
# 0 = never raced, 1 = raced but never beaten, 2 = beaten once,
# 3 = beaten twice or more.  The names below are kept as they are so JSON
# written by earlier versions still loads.  When every area and Bunta
# (NPC 30) is done, the game clears all 31 and adds 1 to "round".
NPC_STATUS = {
    0: "not_encountered",
    1: "encountered",
    2: "defeated_stage_1",
    3: "defeated_stage_2",
}

# The 31 rivals, spelled as in the ROM's list.  A number is a later meeting
# with the same driver (KEISUKE2 = second race against Keisuke).
NPC_NAMES = [
    "ITSUKI", "KENJI", "SHINGO",                             # Myogi
    "TORU", "ATSUO", "MAKO",                                 # Usui
    "TOKYO", "KENTA", "KEISUKE1",                            # Akagi
    "IKETANI", "NAKAZATO", "SUDO1", "RYOSUKE1", "TAKUMI1",   # Akina
    "SEIJI", "SUDO2", "KAI",                                 # Irohazaka
    "MIKI",                                                  # Akina Snow
    "DAIKI", "SAKAI", "TOMO",                                # Happogahara
    "NOBUHIKO", "SAKAMOTO", "WATARU",                        # Shomaru
    "KYOKO", "RYOSUKE2", "EVO5", "EVO6",                     # Tsuchisaka
    "KEISUKE2", "TAKUMI2",                                   # Tsuchisaka, unlocked later
    "BUNTA",                                                 # Akina, last
]
NPC_COUNT = len(NPC_NAMES)

# ─── low-level helpers ────────────────────────────────────────────────

def le_word(data, offset):
    """Read a little-endian 32-bit unsigned word from *data* at *offset*."""
    return struct.unpack_from('<I', data, offset)[0]


def set_le_word(buf, offset, value):
    """Write a little-endian 32-bit unsigned word into *buf* at *offset*."""
    struct.pack_into('<I', buf, offset, value & 0xFFFFFFFF)


# ─── card I/O ─────────────────────────────────────────────────────────

def load_card_body(path):
    """Read a card file and return the 207-byte card body.

    Accepts either a 215-byte protocol frame (what the card reader sends
    over the serial line, see wrap_protocol_frame) or a raw 207-byte body.
    For a frame, the body is bytes 6-212: the 6 bytes before it are the
    start byte and header, the 2 after it the end byte and checksum.
    The frame's start/end bytes and checksum are checked; any other file
    size raises ValueError.
    """
    with open(path, 'rb') as f:
        data = f.read()
    if len(data) == FRAME_LEN:
        if data[0] != 0x02 or data[213] != 0x03:
            raise ValueError(f"{path}: 215-byte file but not a card frame "
                             f"(start/end bytes {data[0]:02x}/{data[213]:02x}, expected 02/03)")
        if frame_checksum(data) != data[214]:
            raise ValueError(f"{path}: frame checksum mismatch (stored {data[214]:02x}, "
                             f"computed {frame_checksum(data):02x}); the file is damaged")
        return data[6:6 + BODY_LEN]
    if len(data) == BODY_LEN:
        return data
    raise ValueError(f"{path}: {len(data)} bytes; a card file is 215 (framed) or 207 (body) bytes")


def load_and_decrypt(path):
    """Decrypt a card file and return (plaintext_195, cipher_seed).

    The cipher seed (first 4 bytes of the body) is returned too, because
    re-encrypting the card later needs the same seed.
    """
    from id3_cipher import decrypt_card
    body = load_card_body(path)
    cipher_seed = struct.unpack_from('<I', body, 0)[0]
    return decrypt_card(body), cipher_seed


def encrypt_card(plaintext, cipher_seed):
    """Encrypt 195-byte plaintext into a 207-byte card body.

    The reverse of id3_cipher.decrypt_card(): encrypt the 195 bytes in one
    run (same cipher, since XOR undoes itself), then cut the result in two
    and put the plain-text "SEGABHR3" marker between the halves.

    Card body layout:
        [0:4]     cipher seed (LE u32)
        [4:138]   ciphertext block 1 (134 bytes)
        [138:146] "SEGABHR3" marker
        [146:207] ciphertext block 2 (61 bytes)
    """
    from id3_cipher import cipher_main
    if len(plaintext) != PLAINTEXT_LEN:
        raise ValueError(f"card plaintext must be {PLAINTEXT_LEN} bytes, got {len(plaintext)}")
    ciphertext = cipher_main(cipher_seed, plaintext)
    body = bytearray(BODY_LEN)
    struct.pack_into('<I', body, 0, cipher_seed)
    body[4:138]   = ciphertext[0:134]
    body[138:146] = b"SEGABHR3"
    body[146:207] = ciphertext[134:195]
    return bytes(body)


def wrap_protocol_frame(body_207):
    """Wrap a 207-byte card body in the 215-byte serial protocol frame.

    Frame layout:
        [0]       STX  (0x02)
        [1:6]     header (d5 33 78 30 30)
        [6:213]   card body (207 bytes)
        [213]     ETX  (0x03)
        [214]     checksum (XOR of bytes 1-213)
    """
    if len(body_207) != BODY_LEN:
        raise ValueError(f"card body must be {BODY_LEN} bytes, got {len(body_207)}")
    frame = bytearray(FRAME_LEN)
    frame[0]     = 0x02                          # STX: "start of text"
    frame[1:6]   = b'\xd5\x33\x78\x30\x30'      # fixed header bytes
    frame[6:213] = body_207
    frame[213]   = 0x03                          # ETX: "end of text"
    frame[214] = frame_checksum(frame)
    return bytes(frame)


def frame_checksum(frame):
    """Checksum of a 215-byte frame: XOR of every byte after STX up to and
    including ETX (bytes 1-213).  The reader recomputes it to catch
    transmission errors."""
    cksum = 0
    for b in frame[1:214]:
        cksum ^= b
    return cksum

# ─── field helpers ────────────────────────────────────────────────────

# Name byte the game uses for a blank.  Short names are padded with it
# (e.g. "TAK" is stored b5 a2 ac dc dc), and the game prints it as a space.
NAME_BLANK = 0xDC

# The game's own character set: NAME_CHARS[byte] is what the game draws for
# that name byte (table of Shift-JIS strings at ROM 0x0c25ec6c).  The ROM's
# full-width letters, digits and symbols are written here as plain ASCII.
# Both alphabets have a long-vowel mark that looks the same; the hiragana one
# (0x88) is written half-width so that every byte keeps its own character.
NAME_CHARS = (
    "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨッラリルレロワヲン"  # 0x00
    "ャュョァィゥェォーガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポ"                          # 0x2f
    "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよっらりるれろわをん"  # 0x51
    "ゃゅょぁぃぅぇぉｰがぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ"                          # 0x80
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"                                                                # 0xa2
    "1234567890"                                                                                # 0xbc
    "<>+*-=;:/\\_|.×○!?()@^~"                                                                    # 0xc6
    " "                                                                                         # 0xdc
)
_NAME_BYTES = {ch: byte for byte, ch in enumerate(NAME_CHARS)}


def decode_name(data, offset=0x04, length=5):
    """Decode the 5-byte player name starting at *offset*.

    Each byte is a position in the game's character set (NAME_CHARS).
    0xDC is a blank; trailing blanks (padding) are dropped.
    Bytes above 0xDC are not characters (the game reads 0xDE and up as a
    blank) and are shown as a hex escape, \\xNN, which encode_name() turns
    back into the same byte, so decode -> encode always gives the original
    5 bytes.  The set has no small Latin letters, so a backslash followed by
    "x" can only be an escape.
    """
    raw = data[offset:offset+length]
    # Trailing blanks are padding; anything before them is shown.
    end = len(raw)
    while end and raw[end - 1] == NAME_BLANK:
        end -= 1
    return ''.join(NAME_CHARS[b] if b <= NAME_BLANK else f'\\x{b:02x}' for b in raw[:end])


def encode_name(name, length=5):
    """Encode a player name string back to card bytes.

    Takes the characters of NAME_CHARS (capital letters, digits, kana, some
    symbols); full-width letters, digits and symbols count as their ASCII
    form.  "{" is accepted as a blank, as older versions of these tools wrote
    it.  \\xNN (as decode_name writes it) stores byte NN as-is.  Raises
    ValueError for a name longer than 5 characters or a character the game
    doesn't have.
    """
    import re
    if not isinstance(name, str):
        raise ValueError(f"name: expected text, got {name!r}")
    out = bytearray()
    for esc, ch in re.findall(r'\\x([0-9a-fA-F]{2})|(.)', name, re.S):
        if esc:
            out.append(int(esc, 16))
            continue
        if '\uff01' <= ch <= '\uff5e':          # full-width -> ASCII
            ch = chr(ord(ch) - 0xFEE0)
        if ch in '{\u3000':
            ch = ' '
        if ch not in _NAME_BYTES:
            raise ValueError(f"name {name!r}: the game has no character {ch!r} (capital "
                             f"letters, digits, kana and some symbols, or \\xNN for a raw byte)")
        out.append(_NAME_BYTES[ch])
    if len(out) > length:
        raise ValueError(f"name {name!r} is {len(out)} characters; the card holds {length}")
    out += bytes([NAME_BLANK] * (length - len(out)))
    return out


def to_fullwidth(s):
    """Convert ASCII string to fullwidth Unicode for printdata.php output.

    The card printer uses Japanese full-width characters ("ＧＲＩＦＦ"),
    which sit at a fixed distance (0xFEE0) above normal ASCII.

    Printable ASCII 0x21-0x7E maps to U+FF01-U+FF5E; space becomes U+3000.
    """
    out = []
    for c in s:
        cp = ord(c)
        if 0x21 <= cp <= 0x7E:
            out.append(chr(cp + 0xFEE0))
        elif c == ' ':
            out.append('\u3000')
        else:
            out.append(c)
    return ''.join(out)


# ─── printdata ────────────────────────────────────────────────────────

def write_printdata(path, *, name, manufacturer, car_name, key_number,
                    areas_str, racer_level, card_image):
    """Write a printdata.php file used by the card-printing web system.

    printdata.php is a tiny PHP file of variables that a card-print web
    page reads to draw a picture of the card.  All keyword arguments are
    strings (or will be converted); key_number is zero-padded to 3 digits.
    """
    fw_name = to_fullwidth(name)
    with open(path, 'w', encoding='utf-8') as f:
        f.write("<?php\n")
        f.write(f'$drivername="{fw_name}";\n')
        f.write(f'$carline1="{manufacturer}";\n')
        f.write(f'$carline2="{car_name}";\n')
        f.write(f'$keyno="{int(key_number):03d}";\n')
        f.write(f'$areas="{areas_str}";\n')
        f.write(f'$racerlevel="{racer_level}";\n')
        f.write(f'$card="{card_image}";\n')
        f.write("?>\n")

# ─── output formatting ───────────────────────────────────────────────

BANNER_WIDTH = 60

# Banners and status lines go to stderr, so a tool's real output (e.g.
# JSON from card_to_json.py) can be piped or redirected cleanly.

def banner(title):
    """Print a banner line for visual separation (to stderr)."""
    print(f"\n{'─' * BANNER_WIDTH}\n  {title}\n{'─' * BANNER_WIDTH}", file=sys.stderr)


def status(msg):
    """Print an indented status line (to stderr)."""
    print(f"  {msg}", file=sys.stderr)


def result_line(label, value, width=20):
    """Print a label: value pair with aligned columns (to stdout)."""
    print(f"  {label:<{width}} {value}")


def utf8_stdio():
    """Make stdout/stderr UTF-8, so printing a non-ASCII car name (∞) can't
    crash.  Windows Python otherwise uses the cp1252 code page when output
    is redirected or piped, and cp1252 has no ∞."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def run_cli(main):
    """Run a tool's main(): set up UTF-8 output, and turn expected errors
    (bad input file, invalid JSON value, ...) into a one-line message and
    exit status 1 instead of a Python traceback."""
    import json
    utf8_stdio()
    try:
        return main()
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as e:
        msg = e.args[0] if isinstance(e, KeyError) and e.args else e
        kind = "missing key" if isinstance(e, KeyError) else type(e).__name__
        sys.exit(f"Error ({kind}): {msg}")
