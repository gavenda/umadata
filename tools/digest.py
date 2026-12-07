#!/usr/bin/env python3
"""Compact per-turn digest of a umadump career folder.

Usage: digest.py CAREER_DIR [--mdb PATH]
  Prints the digest to stdout. Master DB: --mdb, else $UMA_MDB, else <repo>/master.mdb.gz
  (a plain SQLite file despite the .gz name). Without it, IDs are printed instead of names.
"""
import json, sys, glob, os, re, collections, sqlite3

args = sys.argv[1:]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mdb = os.environ.get("UMA_MDB", os.path.join(REPO, "master.mdb.gz"))
if "--mdb" in args:
    i = args.index("--mdb"); mdb = args[i + 1]; del args[i:i + 2]
d = args[0]

TGT = {1: "s", 2: "t", 3: "p", 4: "g", 5: "w", 10: "hp", 20: "mot", 30: "sp"}
CMD_FALLBACK = {101: "Spd", 102: "Pow", 103: "Gut", 105: "Sta", 106: "Wit"}

db = sqlite3.connect(f"file:{mdb}?mode=ro", uri=True) if os.path.exists(mdb) else None
def text(cat, idx, default=None):
    if db is None: return default
    r = db.execute("select text from text_data where category=? and [index]=?", (cat, idx)).fetchone()
    return r[0] if r else default
def short_card(name):  # "[Title] Chara Name" -> "Chara Name"
    return re.sub(r"^\[.*?\]\s*", "", name) if name else name

def stats(c): return "/".join(str(c[k]) for k in ("speed", "stamina", "power", "guts", "wiz"))

# events grouped by turn
evs = collections.defaultdict(list)
for e in json.load(open(f"{d}/events.json"))["events"]:
    lines = [ln for x in e.get("effects", []) for ln in x["text"].split("\n")]
    if e["title"] == "Spark of Inspiration":  # keep only numeric/hint results
        lines = [ln for ln in lines if re.search(r"went (up|down)|hint level", ln)]
    eff = "; ".join(ln.strip().rstrip(".") for ln in lines if ln.strip())
    eff = re.sub(r" went (up|down) by (\d+)", lambda m: ("+" if m[1] == "up" else "-") + m[2], eff)
    eff = re.sub(r"Gained (\d+) hint level\(s\) for ", r"hint+\1 ", eff)
    eff = eff.replace("Friendship with ", "bond ")
    sel = "|".join(s["text"] for s in e.get("selections", []))
    evs[e.get("turn", 0)].append(f"  E {e['title']}" + (f" [opts:{sel}]" if sel else "") + (f" => {eff}" if eff else ""))

by_turn = collections.defaultdict(list)
for f in sorted(glob.glob(f"{d}/turns/turn_*.json")):
    by_turn[int(os.path.basename(f)[5:8])].append(f)

# header + partner names from the first snapshot
first_doc = json.load(open(by_turn[min(by_turn)][0]))["single_mode_load_common"]["chara_info"]
partners = {}
deck = []
for sc in first_doc["support_card_array"]:
    nm = text(75, sc["support_card_id"], str(sc["support_card_id"]))
    partners[sc["position"]] = short_card(nm)
    deck.append(f"{sc['position']}={nm} LB{sc['limit_break_count']}")
if db is not None:
    for pid, cid in db.execute("select partner_id, chara_id from single_mode_unique_chara where scenario_id=?",
                               (first_doc["scenario_id"],)):
        partners[pid] = text(6, cid, str(cid))
card = text(4, first_doc["card_id"], first_doc["card_id"])
out = [f"# {card} | scenario {first_doc['scenario_id']} | stats s/t/p/g/w",
       "# deck: " + ", ".join(deck),
       "# C rows: training L<level> f<fail%> gains w[partners] (! = hint partner)"]

if evs.get(0): out += ["T0 (pre-existing, turn unknown)"] + evs[0]
for t, fs in sorted(by_turn.items()):
    first = json.load(open(fs[0]))["single_mode_load_common"]
    last = json.load(open(fs[-1]))["single_mode_load_common"]
    c, cl = first["chara_info"], last["chara_info"]
    out.append(f"T{t} {stats(c)} hp{c['vital']}/{c['max_vital']} mot{c['motivation']} sp{c['skill_point']} fans{c['fans']}"
               + (f" -> {stats(cl)} hp{cl['vital']} sp{cl['skill_point']}" if len(fs) > 1 else ""))
    cmds = []
    for ci in first["home_info"]["command_info_array"]:
        if not ci.get("is_enable") or ci.get("command_type") != 1: continue  # trainings only
        cid = ci["command_id"]
        name = CMD_FALLBACK.get(cid) or text(55, cid, str(cid))  # labels verified against text_data cat 55
        g = ",".join(f"{TGT.get(p['target_type'], p['target_type'])}{p['value']:+d}"
                     for p in ci.get("params_inc_dec_info_array", []))
        tips = set(ci.get("tips_event_partner_array") or [])
        part = [partners.get(p, str(p)) + ("!" if p in tips else "") for p in ci.get("training_partner_array") or []]
        cmds.append(f"{name}L{ci.get('level', '')} f{ci.get('failure_rate', 0)}% {g}" + (f" w[{', '.join(part)}]" if part else ""))
    if cmds: out.append("  C " + " | ".join(cmds))
    out.extend(evs.get(t, []))
print("\n".join(out))
