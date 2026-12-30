#!/usr/bin/env python3
"""Print the main fields of every test card, one line per card, and save the
decrypted bytes in analysis/plaintexts.json (git-ignored) for hexdump.py."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from id3_common import load_and_decrypt, known_cards
from card_to_json import decode_card_to_dict

paths = [p for _, p in known_cards()]
out = {}
for p in paths:
    cid = os.path.basename(p)
    dec, seed = load_and_decrypt(p)
    out[cid] = dec.hex()
    d = decode_card_to_dict(dec, cid, seed)
    print(f"{cid}  {d['name']!r:10} car={d['car']['index']:2} key={d['key_number']:3} "
          f"areas={''.join('1' if v else '0' for v in d['areas_beaten'].values())} "
          f"lvl={d['dr_level']:3} plays={d['plays_remaining']:3} npc={d['npcs_defeated']}")
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'plaintexts.json'), 'w') as f:
    json.dump(out, f, indent=1)
