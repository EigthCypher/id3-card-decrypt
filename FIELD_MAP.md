# Card field map: what each field means in the game

Worked out from the export program's code and data (GDS-0033), 2026-11-28, without testing cards in the game.
Bit positions are in `id3_common.WORD_FIELDS`. This file gives what each field *means*, the RAM copy the
parser (`0x0C1AAA20`) writes, and the code that uses it.

Confidence: **sure** = read directly in code or text; **likely** = strong code evidence, no label seen;
**guess** = weak evidence.

Corrected 2026-12-25 from the decompiled program: `Rival`, `b_lv_*`, `e1e2`, `wheelid`, `wheelcnt`, `ero`, `lcl_ver`, `tunedoff`, `use_tbl`.

**Checked 2026-12-29 by running the game's own card reader and writer** (`0x0C1AAA20`, `0x0C1AA3C0`) in an SH-4 interpreter
on 10 real and 360 random cards: every field below has the same value in the game and in the decoder. That proves places
and values; the meanings come from reading the code.

## Identity and car

| Field (game name) | RAM | Meaning | Conf. |
|---|---|---|---|
| `Points` | `0x0C31C9E4` | Points total. Unlocks tuning steps: each tuning entry has a points threshold, and maintenance comes every 15,000 points. | sure |
| `Name` | `0x0C31C9C8` | 5-character player name in the game's own character set (table `0x0C25EC6C`: katakana, hiragana, A-Z, digits 1-9 and 0, symbols; `id3_common.NAME_CHARS`). | sure |
| `key` | `0x0C31CE24` | 3-digit key number printed on the card. | sure |
| `carMdlID` | `0x0C31C9AC` | Car model 0-34 (`CAR_MODELS`). | sure |
| `maker` | `0x0C31C9C4` | Manufacturer page on the car-select screen. Derived from the car. | likely |
| `color` | `0x0C31C9DC` | Body colour index on the colour-select screen (0-4; 5 is unused, which is how the Acty mod gets its slot). Passed to the model colour setter `0x0C028660`. | sure |
| `isManual` | `0x0C31C9E0` | Transmission: 1 = manual (MT), 0 = automatic (AT). | sure |

## Story mode and rivals

| Field | RAM | Meaning | Conf. |
|---|---|---|---|
| `conqPrt` (areas) | `0x0C31CE14`.. | Areas beaten, one bit per course (course numbering as `COURSE_NAMES`). | sure |
| `dr_level` | `0x0C31CB8C` | **Racer level.** Recalculated from progress at race start (`0x0C05D02E`); if it went up, the level-up screen plays. Also copied to `0x0C31CE08` for the card print, so it is **the number of stars printed on the card** ("Driver HOSI PRINT"). | sure |
| `Rival` (31 NPCs, 2 bits) | `0x0C31CA10` | Record against each story rival. The encoder (`0x0C1AA4EC`) writes **0 = never raced, 1 = raced but never beaten, 2 = beaten once, 3 = beaten twice or more**. In RAM the high nibble counts wins and the low nibble counts **losses** (each up to 15); the rival drives slower the more often you have lost to him. Read when setting up a rival race (`0x0C133CDE`). NPC order is the ROM list at `0x0C26F48C`. | sure |
| `round` | `0x0C31CA30` | **Legend of the Street loops completed.** When the card loads, if every area's rivals and Bunta (NPC 30) are done, the parser (`0x0C1AAC62`..) clears all 31 rival records and adds 1, capped at 7. Rivals per area are 3,3,3,5,3,3,3,4,1. | sure |
| `b_lv_*` (8 × 4 bits) | `0x0C31CDD4` | **Bunta challenge level per course**, in this order: Myogi, Usui, Akagi, Akina, Happogahara, Irohazaka, Shomaru, Tsuchisaka (ez, nm, hd, df, vh, uh, sy, tu). Chooses which Bunta race loads (`0x0C182CC6`, "crsID %d BuntaLevel %d"). The parser also stores the highest of the 8 at `0x0C31CDFC`. | sure |

## Tuning

| Field | Meaning | Conf. |
|---|---|---|
| `partsCrs` (`0x0C31CA34`) | **Customization option**: NORMAL or OPTION A-D (screens `OPTCRS`, `V3SS07TU`; debug name "ShopNum"). Each option is a per-car tuning spec named after a character ("TAK TYPE", "BUNTA TYPE", …). Lists are in the car table at `0x0C30ECD0` (32 bytes per car). "CHANGE CUSTOMIZATION OPTION" resets the parts. | sure |
| `partsSeq` (`0x0C31CA35`) | **Step reached in that course.** After the course is finished, it counts maintenance steps instead. | sure |
| `fsp` | Slot 0: FRONT SPOILER (some cars: FOG LAMPS, AERO SET, FULL FENDER KIT) | sure |
| `bon` | Slot 1: HOOD / CARBON HOOD / AERODYNAMIC HOOD (some cars: INTERCOOLER SCOOP, HARDTOP, SOFTTOP) | sure |
| `mir` | Slot 2: MIRRORS / AERODYNAMIC MIRRORS | sure |
| `sid` | Slot 3: SIDE SKIRT (some cars: OVER FENDER) | sure |
| `bmp` | Slot 4: REAR BUMPER (some cars: CARBON TRUNK, MUD GUARD) | sure |
| `rsp` | Slot 5: REAR SPOILER (one car: REAR SPOILERLESS) | sure |
| `muf` | Slot 6: MUFFLER | sure |
| `whl` | Slot 7: WHEELS (can be upgraded up to 3 times) | sure |
| `pow` | Slot 8: **engine stage**. 1 = STEP1 Adjust Intake-Exhaust, 2 = STEP2 Adjust Cooling System, 3 = STEP3 Change ECU, 4 = STEP4 Up Stress Resistance, 5 = STEP5 (Adjust Drive System, Install Turbocharger, Racing Engine, Supercharger and so on, depending on the car). 6-63 = maintenance steps ("Change High Grade Engine Oil" … "Reset ECU"). **The race does read it** (corrected 2026-12-05): card slot 8 → `0x0C31CA40` (game state +0xA4) → race setup `0x0C159790` → `0x0C9015F0` → top-speed bonus table `0x0C28866C` (0, +0.3, +0.6, +0.9, +1.2, +1.5 km/h for STEP1-5, then +0.03 per maintenance step, up to +3.24 at 63), added in `0x0C15CEC0`. | sure |
| `stk` | Slot 9: STICKER (team stickers: RED SUNS, SPEED STARS, EMPEROR, SEVEN STAR RACERS, FUJIWARA TOFU SHOP; one car gets SMOKE FILM) | sure |
| `e1e2` | Debug name **"PK_OTHER"** (next to "PK_POWER" = `pow`). **e1 = the special last engine step of some cars is fitted** (set at `0x0C071300`). It becomes car-object bit 30 (`0x0C028720`), which shows other parts on some cars, picks another engine sound setting, and on the EVO III with a muffler switches on the exhaust flames. e2 (`0x0C028760`) is a leftover: no Ver.2 or Ver.3 program ever sets it, and the car code ignores it. | sure |
| `wheelid` (`0x0C31CA36`) | Entry in the car's wheel list (`0x0C0DDB20`) that is offered, or was fitted last (debug "GetWheelID"). It is drawn at random after every race, so it changes even when nothing is offered. | sure |
| `wheelcnt` (`0x0C31CA37`) | **Races since the last wheel offer, 0 to 2** (debug "GetWheelCnt"). At 2, with enough points, `tunecomp` set and no maintenance step due, the wheel screen comes and it goes back to 0. | sure |
| `tunecomp` | Flag: **"CUSTOMIZATION COMPLETE!!"** (tuning option finished). On every test card it is set exactly when `pow` ≥ 7, i.e. once maintenance has started. | sure |
| `maintcomp` | Flag: every maintenance step done (set at `0x0C071116` when `partsSeq` reaches the end of the maintenance list). | sure |

## Tuning: sound, not speed

`pow` and `muf` choose the **engine sound pack** (`0x0C067A00` calls the engine-pack loader `0x0C142580`): 0 = stock, 1 = muffler fitted, 2 = STEP2, 3 = STEP3-4, 4 = STEP5. A Trueno with STEP5 on a Normal/A/B option gets its own pack, 35. No path from tuning into the race physics was found.

## Versus

The versus result routine is `0x0C16E030` (runs only in mode 3).

| Field | Meaning | Conf. |
|---|---|---|
| `win`, `lose` | Versus wins and losses, capped at 999. | sure |
| `win_cont` | CONSECUTIVE VICTORIES: current streak, capped at 99, reset to 0 by a loss. | sure |
| `level` | **BATTLE LEVEL** (versus level), 0-99. | sure |
| `vs_exp` | Versus experience, 0-99. A win adds and a loss subtracts an amount from a table keyed on your level band (≤10, 11-20, 21-30, >30) and the level gap to the opponent (−3…+3). Over 99: level +1, exp −100. Under 0: level −1, exp +100. | sure |
| `vslv_max` | Highest versus level reached (capped at 30). | sure |

## Options (set on the in-game option screen)

| Field | RAM | Meaning | Conf. |
|---|---|---|---|
| `bgm` | `0x0C31CE3C` | BGM: 0 ON / 1 OFF / 2 FIX (`iBgmSel_ctor` `0x0C113F60`, `iBgmSel_confirm` `0x0C1140A0`). | sure |
| `bgm_num` | `0x0C31CE3D` | Song chosen in the BGM menu: 0-10, 11 = no music. | sure |
| `navi` | `0x0C31CE3E` | NAVIGATION WINDOW: 0 ON / 1 OFF / 2 PAPER CUP (`race_create_hud` `0x0C064820`). | sure |
| `steering` | `0x0C31CE3F` | STEERING, LOOSE ↔ STIFF, 1-9, stored as setting − 1. | sure |
| `timedisp` | `0x0C31CE40` | TIME DISPLAY: NORMAL / SIMPLE. Read by the race HUD (`0x0C06493E`, `0x0C0C76E2`). | sure |
| `forceend` | `0x0C31CE41` | FORCED QUIT on/off. Read in the race time-up logic (`0x0C067F6E`, "timeupflag"). | sure |
| `tunedoff` | `0x0C31CE42` | **Leftover, never used.** All eight Ver.2 and Ver.3 programs that can be read only copy it between card and RAM and print it, so it is always 0. The name suggests a "tuning off" option that was dropped (guess). | sure: unused |
| `objeye` | flag `0x80` at `0x0C31CE38` | Camera view (the "Change View" button): 0 = driver's view, 1 = behind the car (`race_check_buttons` `0x0C0683C0`). It is also forced by an operator setting at game start (`0x0C050C6E`). | sure |

## Card housekeeping

| Field | Meaning | Conf. |
|---|---|---|
| `useNum` | **Plays left until the NEXT INSPECTION.** "When your car is due for an inspection, your Initial D card must be renewed." Lowered each play ("CardUseNum: %d -> %d"). | sure |
| `unusable` | This card has been replaced by a new one: set on the old card at renewal (`0x0C1031C0`..) and at transfer (`0x0C105900`..), cleared for the new card. The card-in screen (`0x0C0FC140`..) refuses it. | sure |
| `ero` | **The player entered a rude name and the game replaced it with SEGA** (name entry `0x0C1279C0`, list at `0x0C31BCC8`). Nothing clears it, and only the card routines read it. | sure |
| `isNight` (36 bits) | Each time-attack record was set at night. | sure |
| `lcl_ver` (`0xB0` bits 1-3) | **Colour revision of the card**, stored at `0x0C31CE60`. 0 = made before the colours were revised, 1 = colour chosen since. See "Where `lcl_ver` comes from". In Ver.3 it is always 1. | sure (what it does); the name's meaning is a guess |
| `use_tbl` (`0xBC` bits 5-7) | Which table of section shares the best times were stored with. Always 1. The debug dump shows a fixed 0. | sure |
| `dispdiff`, `dust1`, `dust2`, `reserve1-3` | Printed as constant 0 by the debug dump: no card bits behind them. | sure |
| `0x11-0x13` | Never read. | sure |
| `reserved` (`0xC2`) | Always 0. 16 bits in the game, but only the low byte fits: the game encrypts 199 bytes and the card takes 195. | sure |

## Where `lcl_ver` comes from

Found 2026-12-29 by comparing the programs (`analysis/field_access.py`). The first Japanese Ver.2 (GDS-0026) does not have the
field. Rev.A added it (Ver.2 card word 0x30, bits 18-21), and rev.B and the export Ver.2 (GDS-0027) have it too:

- Finishing the colour-select screen sets it to 1 (export Ver.2 `0x0C18B7AE`).
- Reading a card that still has 0 sets it to 1. If the car is the **Integra Type R** (car 17), the game also sets flag
  `0x400000` (export Ver.2 `0x0C180C42`), and the menus then go to a different next screen. The game's own name for that flag
  is `SELFLAG_INTGRCOLOR`, so that screen must be the colour selection (not followed to the end in the code).

So it marks cards from before the Integra's colours changed, to give their owners one new choice. Ver.3 kept the field and the
flag's checks (`0x0C0FBB20`, `0x0C1031C0`, `0x0C129240`), but never sets the flag: taking over a Ver.2 card sets `lcl_ver` to 1.

## Which programs were compared

Ver.2: GDS-0026, 0026A, 0026B, 0027. Ver.3: GDS-0032B, 0032C, 0033, 0039A. Not possible: 0039B (Cycraft rev.B) is encrypted.
Ver.1 (GDS-0025) has another card format. Every other field above comes from the Ver.3 export program (0033).

## Still open

Nothing about what is stored on the card: every bit has a known place, and a known use or a proven lack of one.
