#!/usr/bin/env python3
"""Knowledge library: turn call and video transcripts into two searchable shelves.

  my-words/     what the owner said
  their-words/  what customers and guests said

Plain Python 3.9+, nothing to install, nothing leaves the computer.

  library.py init FOLDER --me "Your Name" [--also "Name on Zoom"]
  library.py speakers FILE                       who is talking in this file
  library.py add FOLDER FILE --date YYYY-MM-DD --kind "sales call" [--title T]
                 [--is "Speaker 1=Your Name"] [--not-a-name "Rule One"] [--solo]
  library.py pending FOLDER TRANSCRIPTS_FOLDER   files that are not in the library yet
  library.py search FOLDER WORDS [--mine|--theirs] [--kind K] [--outdated] [--limit N]
  library.py show FOLDER ID [--around N]         one moment, both sides
  library.py check FOLDER DRAFT                  did I really say this?
  library.py label FOLDER ID outdated|unsure|clear [--note "what is true now"]
  library.py remove FOLDER ID --yes              delete a call for good, backups too
  library.py build FOLDER                        rebuild both shelves from the originals
  library.py status FOLDER
"""
import argparse
import datetime
import difflib
import hashlib
import html
import json
import re
import shutil
import sys
from pathlib import Path

TYPES = {".vtt", ".srt", ".txt", ".md", ".json"}
CLOCK = r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?"
NAME = r"[^\W\d_][\w.'’\- ]{0,38}(?:\([^)]{1,20}\))?"


def stop(message):
    sys.exit("STOPPED: " + message)


def words(text):
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)?", text.lower().replace("’", "'"))


def tidy(text):
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


# ---------- reading transcripts ----------

def label_of(line):
    m = re.match(r"([^:\n]{1,70}):\s+(.*)", line, re.S)
    return (m[1].strip(), m[2]) if m else (None, line)


def split_name(text, known):
    """'Speaker Name: hello' -> ('Speaker Name', 'hello'). Not a known name -> (None, text)."""
    name, rest = label_of(text)
    return (name, rest) if name in known else (None, text)


def looks_like_name(text):
    return bool(re.fullmatch(NAME, text)) and len(text.split()) <= 5 and all(
        w[0].isupper() or not w[0].isalpha() for w in text.split())


def speakers_in(lines, ask):
    """The names this file puts before the words. Empty if it doesn't use names.

    People call themselves 'Name, CPA', "name's phone" or 'Business | Name', so once a file
    clearly uses names, any label that keeps coming back counts. A label seen only once could be a
    person or could be 'Rule One: start small', so it goes on the ask list instead of being guessed."""
    lines = [l for l in lines if l]
    labels = [x for x in (label_of(l)[0] for l in lines) if x and x not in ask["skip"]]
    sure = sum(looks_like_name(x) or labels.count(x) > 1 for x in labels)
    every = len(labels) >= len(lines) * 0.95
    if not labels or len(labels) < len(lines) * 0.4 or (sure < len(labels) * 0.5 and not every):
        return {x for x in labels if x in ask["sure"]}
    names = {x for x in labels if every or labels.count(x) > 1 or looks_like_name(x) or x in ask["sure"]}
    ask["once"] = {x for x in names if labels.count(x) == 1 and x not in ask["sure"]}
    ask["every"] = every
    return names


def read_captions(raw, ask):
    """Subtitle files: .vtt and .srt."""
    out, who = [], None
    blocks = re.split(r"\n\s*\n", raw)
    names = speakers_in([b.split("-->")[1].split("\n", 1)[1].strip() for b in blocks
                   if "-->" in b and "\n" in b.split("-->")[1]], ask)
    if not ask.get("every"):
        ask["doubts"] |= ask.get("once", set())
    for block in blocks:
        lines = block.strip().split("\n")
        at = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if at is None:
            continue
        time = lines[at].split("-->")[0].strip()
        text = " ".join(lines[at + 1:])
        tag = re.match(r"\s*<v(?:\.[^ >]*)?\s+([^>]+)>", text)
        text = tidy(re.sub(r"<[^>]+>", "", text))
        if tag:
            who = tag[1].strip()
        else:
            name, text = split_name(text, names)
            who = name or who
        if text:
            out.append((who, time, text))
    return out


def read_json(raw):
    """Any JSON export that holds a list of {speaker, text}."""
    def find(node):
        if isinstance(node, list):
            if node and all(isinstance(x, dict) for x in node) and any(pick(x, TEXT) for x in node):
                return node
            for x in node:
                hit = find(x)
                if hit:
                    return hit
        elif isinstance(node, dict):
            for x in node.values():
                hit = find(x)
                if hit:
                    return hit
        return None

    def pick(item, keys):
        for k in keys:
            v = item.get(k)
            if isinstance(v, dict):
                v = v.get("name") or v.get("display_name")
            if v not in (None, ""):
                return str(v)
        return ""

    TEXT = ("text", "sentence", "transcript", "content", "words")
    WHO = ("speaker_name", "speaker", "speakerName", "name", "participant")
    WHEN = ("start_time", "startTime", "start", "timestamp", "time")
    rows = find(json.loads(raw)) or []
    return [(pick(r, WHO) or None, pick(r, WHEN), tidy(pick(r, TEXT))) for r in rows if pick(r, TEXT)]


def read_text(raw, ask):
    """Plain text in the common layouts:
    'Name: words', '[00:01:05] Name: words', '00:01:05 Name: words',
    or a line with the name and time and the words underneath."""
    out, who, time, buf = [], None, "", []

    def flush():
        text = tidy(" ".join(buf))
        if text:
            out.append((who, time, text))
        buf.clear()

    lines = [l.strip().replace("**", "") for l in raw.split("\n") if l.strip()]
    clock = rf"[\[(]?({CLOCK})(?:\s*[AaPp]\.?[Mm]\.?)?[\])]?"
    stamped = rf"{clock}\s*[-–|]?\s*(.*)"

    def header(line):
        """'Speaker Name  1:05 PM' or '1:05 Speaker Name' on a line of its own -> (label, time)."""
        m = re.fullmatch(rf"([^:]{{1,70}}?)\s*(?:\bat\b|[|,\-–])?\s*{clock}", line)
        if m and m[1].strip():
            return m[1].strip(), m[2]
        m = re.fullmatch(rf"{clock}\s*[-–|]?\s*([^:]{{1,70}})", line)
        return (m[2].strip(), m[1]) if m else (None, None)

    labels = [h for h in (header(l)[0] for l in lines) if h and h not in ask["skip"]]
    heads = {h for h in labels if h in ask["sure"] or looks_like_name(h)}
    # words sit on the line underneath, so a file made only of 'time words' lines isn't this layout
    under = sum(bool(header(l)[0]) and not header(n)[0] for l, n in zip(lines, lines[1:]))
    has_above = len(labels) >= 2 and heads and under >= len(labels) * 0.6
    if has_above:
        heads |= {h for h in labels if labels.count(h) > 1}
        ask["doubts"] |= {h for h in labels if h not in ask["sure"] and (h not in heads or labels.count(h) == 1)}
    names, stamps = set(), False
    if not has_above:
        names = speakers_in([m[2] for m in (re.match(stamped, l) for l in lines) if m], ask)
        stamps = bool(names)
        if not names:
            names = speakers_in(lines, ask)
            ask["doubts"] |= ask.get("once", set())

    for line in raw.split("\n"):
        s = line.strip().replace("**", "")
        if not s or re.fullmatch(r"[-=_#*\s]+", s) or s.startswith("# "):
            continue
        head, at = header(s)
        if has_above and head in heads:
            flush()
            who, time = head, at
            continue
        m = re.match(stamped, s) if not has_above else None
        stamp, rest = (m[1], m[2]) if m else ("", s)
        name, words_ = split_name(rest, names) if stamp or not stamps else (None, rest)
        if name or stamp:
            flush()
            who, time = name or who, stamp or ""
        if words_:
            buf.append(words_)
    flush()
    return out


def read(path, sure=(), skip=(), doubts=None):
    """[who, time, words] for each turn. `doubts` collects labels that may or may not be people."""
    ask = {"sure": set(sure), "skip": set(skip), "doubts": set()}
    path = Path(path)
    if path.suffix.lower() not in TYPES:
        stop(f"{path.name} is not a transcript. I read {', '.join(sorted(TYPES))}. "
             "If this is a recording, transcribe it first. If it is a Word file or PDF, save it as .txt.")
    raw = path.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    if path.suffix.lower() == ".json":
        try:
            turns = read_json(raw)
        except ValueError:
            stop(f"{path.name} is not valid JSON.")
    elif "-->" in raw:
        turns = read_captions(raw, ask)
    else:
        turns = read_text(raw, ask)
    if not turns:
        stop(f"I found no spoken words in {path.name}.")
    if doubts is not None:
        doubts |= ask["doubts"]
    joined = []
    for who, time, text in turns:       # one turn = everything until someone else talks
        if joined and joined[-1][0] == who and len(joined[-1][2]) < 700:
            joined[-1][2] += " " + text
        else:
            joined.append([who, time, text])
    return joined


# ---------- the library on disk ----------

class Library:
    def __init__(self, folder):
        self.root = Path(folder).expanduser()
        self.file = self.root / "library.json"
        if not self.file.exists():
            stop(f"no library in {self.root}. Run init first.")
        self.data = json.loads(self.file.read_text(encoding="utf-8"))

    def save(self):
        temp = self.file.with_suffix(".tmp")
        temp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")
        temp.replace(self.file)

    def is_me(self, name):
        return bool(name) and name.lower().strip() in {n.lower() for n in self.data["me"]}

    def read(self, item):
        return read(self.root / "originals" / item["file"], set(item["names"]) | set(self.data["me"]),
                    item.get("not_names", []))

    def turns(self, call=None):
        for item in self.data["calls"]:
            if call and item["id"] != call:
                continue
            for n, (who, time, text) in enumerate(self.read(item), 1):
                who = item["names"].get(who or "", who)
                key = f"{item['id']}#{n:04d}"
                yield {"id": key, "call": item, "who": who or "Unknown", "time": time, "text": text,
                       "me": item["solo"] or self.is_me(who), "label": self.data["labels"].get(key)}


def cmd_init(a):
    root = Path(a.folder).expanduser()
    if (root / "library.json").exists():
        stop(f"there is already a library in {root}.")
    for d in ("originals", "my-words", "their-words", "backups"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text("# Private calls. Nothing in this folder is ever uploaded.\n*\n")
    (root / "my-voice.md").write_text(
        "# How I sound\n\nFill this in, or ask your AI to draft it from my-words and correct it.\n\n"
        "- Words I use a lot:\n- Words I never use:\n- How I open:\n- How I say no:\n- Emojis, yes or no:\n",
        encoding="utf-8")
    json.dump({"me": [a.me] + a.also, "calls": [], "labels": {}},
              open(root / "library.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"Library ready: {root}\nMe: {', '.join([a.me] + a.also)}")


def cmd_speakers(a):
    count, doubts = {}, set()
    for who, _, text in read(a.file, doubts=doubts):
        count.setdefault(who or "(no name)", [0, text[:90]])[0] += len(words(text))
    for who, (n, first) in sorted(count.items(), key=lambda x: -x[1][0]):
        print(f"{who}: {n} words. Starts: \"{first}\"")
    if doubts:
        print("Person or not? Check these: " + ", ".join(sorted(doubts)))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cmd_add(a):
    lib, src = Library(a.folder), Path(a.file).expanduser()
    if not src.exists():
        stop(f"I can't find {src}.")
    try:
        datetime.date.fromisoformat(a.date)
    except ValueError:
        stop("the date has to look like 2027-01-15.")
    code = digest(src)
    twin = next((c for c in lib.data["calls"] if c["sha"] == code), None)
    if twin:
        stop(f"this file is already in the library as {twin['id']}.")
    names = {}
    for pair in a.names:
        old, eq, new = pair.partition("=")
        if not eq:
            stop('--is needs the form "Speaker 1=Real Name".')
        names[old.strip()] = new.strip()
    doubts = set()
    found = {who for who, _, _ in read(src, set(names) | set(lib.data["me"]), a.not_names, doubts)}
    unknown = set(names) - {f or "" for f in found}
    if unknown:
        stop(f"nobody in this file is called {', '.join(sorted(unknown))}. I see: "
             + ", ".join(sorted(f or '(no name)' for f in found)))
    doubts -= {n for n in doubts if lib.is_me(n)}
    if doubts:
        stop("I'm not sure if these are people: " + ", ".join(sorted(doubts))
             + '. For a person, add --is "Name=Name". If it is part of what someone said, add --not-a-name "Name".')
    if a.solo and len(found) > 1:
        stop("--solo is for files where nobody else talks. I see: " + ", ".join(sorted(f or "(no name)" for f in found)))
    if not a.solo and not any(lib.is_me(names.get(f or "", f)) for f in found):
        stop(f"I can't tell which speaker is {lib.data['me'][0]}. I see: "
             + ", ".join(sorted(f or '(no name)' for f in found))
             + '. Use --is "that name=' + lib.data["me"][0] + '", or --solo if nobody else talks.')
    slug = "-".join(words(a.title or a.kind))[:50] or "call"
    call_id, n = f"{a.date}-{slug}", 2
    while any(c["id"] == call_id for c in lib.data["calls"]):
        call_id, n = f"{a.date}-{slug}-{n}", n + 1
    kept = call_id + src.suffix.lower()
    shutil.copy2(src, lib.root / "originals" / kept)
    lib.data["calls"].append({"id": call_id, "file": kept, "sha": code, "date": a.date, "kind": a.kind,
                              "title": a.title or a.kind, "names": names, "not_names": a.not_names, "solo": a.solo})
    lib.save()
    build(lib)
    mine = sum(len(words(t["text"])) for t in lib.turns(call_id) if t["me"])
    theirs = sum(len(words(t["text"])) for t in lib.turns(call_id) if not t["me"])
    print(f"Added {call_id}: {mine} of my words, {theirs} of theirs.")
    if a.solo and None in found:
        print("No names in this file, so every word was saved as mine. If anyone else talks in it, remove it.")


def build(lib):
    """Rebuild both shelves next to the old ones, prove no word was lost, then swap."""
    if any(lib.root.joinpath("my-words").iterdir()):
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        for d in ("my-words", "their-words"):
            shutil.copytree(lib.root / d, lib.root / "backups" / stamp / d)
        shutil.copy2(lib.file, lib.root / "backups" / stamp / "library.json")
        for old in sorted((lib.root / "backups").iterdir())[:-5]:
            shutil.rmtree(old)
    fresh = lib.root / ".building"
    shutil.rmtree(fresh, ignore_errors=True)
    for item in lib.data["calls"]:
        if digest(lib.root / "originals" / item["file"]) != item["sha"]:
            stop(f"the original of {item['id']} was changed after it was added. Nothing was rebuilt.")
        pages = {"my-words": [], "their-words": []}
        for t in lib.turns(item["id"]):
            note = f" [{t['label']['is'].upper()}: {t['label'].get('note') or 'no note'}]" if t["label"] else ""
            pages["my-words" if t["me"] else "their-words"].append(
                f"**{t['id']}** {t['who']} {t['time']}{note}\n\n{t['text']}\n")
        for shelf, blocks in pages.items():
            (fresh / shelf).mkdir(parents=True, exist_ok=True)
            if blocks:
                (fresh / shelf / f"{item['id']}.md").write_text(
                    f"# {item['title']}\n\n{item['date']} | {item['kind']} | exact words, not edited\n\n"
                    + "\n".join(blocks), encoding="utf-8")
        want = sum(len(words(x[2])) for x in lib.read(item))
        got = 0
        for shelf in pages:
            page = fresh / shelf / f"{item['id']}.md"
            if page.exists():
                got += sum(len(words(b.split("\n\n")[1])) for b in
                           page.read_text(encoding="utf-8").split("\n**")[1:])
        if want != got:
            shutil.rmtree(fresh)
            stop(f"{item['id']} has {want} words in the original and {got} in the library. Nothing was changed.")
    for shelf in ("my-words", "their-words"):
        shutil.rmtree(lib.root / shelf)
        if (fresh / shelf).exists():
            (fresh / shelf).rename(lib.root / shelf)
        else:
            (lib.root / shelf).mkdir()
    shutil.rmtree(fresh, ignore_errors=True)


def cmd_remove(a):
    lib = Library(a.folder)
    item = next((c for c in lib.data["calls"] if c["id"] == a.id), None)
    if not item:
        stop(f"I can't find {a.id}.")
    if not a.yes:
        stop(f"this deletes {a.id} ({item['title']}) and all backups, and can't be undone. Add --yes to do it.")
    lib.data["calls"].remove(item)
    lib.data["labels"] = {k: v for k, v in lib.data["labels"].items() if k.split("#")[0] != a.id}
    build(lib)
    lib.save()
    (lib.root / "originals" / item["file"]).unlink()
    shutil.rmtree(lib.root / "backups")     # older copies still hold this call
    (lib.root / "backups").mkdir()
    print(f"Removed {a.id}. The file you added it from is still wherever you keep it.")


def cmd_build(a):
    lib = Library(a.folder)
    build(lib)
    print(f"Rebuilt {len(lib.data['calls'])} calls. Every word matches the originals.")


def cmd_pending(a):
    lib = Library(a.folder)
    have = {c["sha"] for c in lib.data["calls"]}
    new = [p for p in sorted(Path(a.transcripts).expanduser().rglob("*"))
           if p.suffix.lower() in TYPES and p.is_file() and digest(p) not in have]
    print("\n".join(str(p) for p in new) if new else "Nothing new.")


def cmd_search(a):
    lib, want = Library(a.folder), words(" ".join(a.words))
    if not want:
        stop("give me a word to look for.")
    hits, hidden = {True: [], False: []}, 0
    for t in lib.turns():
        if a.kind and t["call"]["kind"].lower() != a.kind.lower():
            continue
        has = words(t["text"])
        if not all(any(h.startswith(w) for h in has) for w in want):
            continue
        if t["label"] and t["label"]["is"] == "outdated" and not a.outdated:
            hidden += 1
            continue
        score = (" ".join(want) in " ".join(has), t["call"]["date"])
        hits[t["me"]].append((score, t))
    for me, title in ((True, "MY WORDS"), (False, "THEIR WORDS")):
        if (a.mine and not me) or (a.theirs and me):
            continue
        rows = sorted(hits[me], key=lambda x: x[0], reverse=True)
        print(f"\n{title}: {len(rows)} found")
        for _, t in rows[:a.limit]:
            low = t["text"].lower()
            at = max(low.find(want[0]), 0)
            cut = t["text"][max(at - 120, 0):at + 220]
            flag = f" [{t['label']['is'].upper()}: {t['label'].get('note') or 'check first'}]" if t["label"] else ""
            print(f"\n  {t['id']} | {t['call']['kind']}{flag}\n  ...{cut}...")
    if hidden:
        print(f"\n{hidden} outdated passage(s) hidden. Add --outdated to see them.")


def cmd_show(a):
    lib = Library(a.folder)
    call, _, n = a.id.partition("#")
    if not n.isdigit():
        stop("an ID looks like 2027-01-15-sales-call#0012.")
    rows = [t for t in lib.turns(call) if abs(int(t["id"].split("#")[1]) - int(n)) <= a.around]
    if not rows:
        stop(f"I can't find {a.id}.")
    for t in rows:
        mark = ">>" if t["id"] == a.id else "  "
        flag = f" [{t['label']['is'].upper()}: {t['label'].get('note') or 'check first'}]" if t["label"] else ""
        print(f"{mark} {t['id']} {'ME' if t['me'] else t['who']} {t['time']}{flag}\n   {t['text']}\n")


def cmd_label(a):
    lib = Library(a.folder)
    if not any(t["id"] == a.id for t in lib.turns(a.id.split("#")[0])):
        stop(f"I can't find {a.id}.")
    if a.label == "clear":
        lib.data["labels"].pop(a.id, None)
    else:
        lib.data["labels"][a.id] = {"is": a.label, "note": a.note}
    lib.save()
    build(lib)
    print(f"{a.id}: {a.label}")


def cmd_check(a):
    lib = Library(a.folder)
    mine, theirs = [], []
    for t in lib.turns():
        (mine if t["me"] else theirs).append((t, words(t["text"])))
    draft = Path(a.draft).expanduser().read_text(encoding="utf-8")
    lines = [s for l in draft.split("\n") for s in re.split(r"(?<=[.!?])\s+", l.strip(" #>*-")) if s]
    tally, short = {}, []

    def holds(pool, sentence):
        joined = " " + " ".join(sentence) + " "
        return next((t for t, w in pool if joined in " " + " ".join(w) + " "), None)

    def closest(sentence):
        best, where, size, want = 0, None, len(sentence), set(sentence)
        for t, w in mine:
            if len(want & set(w)) / len(want) <= max(best, 0.55):
                continue
            for i in range(0, max(len(w) - size, 0) + 1, max(size // 4, 1)):
                piece = w[i:i + size + 3]
                r = difflib.SequenceMatcher(None, sentence, piece, autojunk=False).ratio()
                if r > best:
                    best, where = r, t
        return best, where

    for line in lines:
        s = words(line)
        if len(s) < 4:
            if s:
                short.append(line)
            continue
        hit = holds(mine, s)
        if hit:
            verdict = "SAID"
        elif holds(theirs, s):
            verdict, hit = "CUSTOMER'S WORDS", holds(theirs, s)
        else:
            score, hit = closest(s)
            verdict = "CLOSE" if score >= 0.6 else "NOT FOUND"
        if hit and hit["label"] and verdict in ("SAID", "CLOSE"):
            verdict = f"{verdict}, {hit['label']['is'].upper()}"
        tally[verdict] = tally.get(verdict, 0) + 1
        print(f"{verdict:18} {line}" + (f"\n{'':18} {hit['id']}" if hit and verdict != "NOT FOUND" else ""))
    print("\n" + ", ".join(f"{k}: {v}" for k, v in tally.items()))
    if short:
        print("Too short to check, so read these yourself: " + " | ".join(short))
    print("CLOSE = read the moment and compare. NOT FOUND = not in the library, so confirm it before you publish it as yours."
          " CUSTOMER'S WORDS = a customer said it, not you.")


def cmd_status(a):
    lib = Library(a.folder)
    kinds, total = {}, {True: 0, False: 0}
    for c in lib.data["calls"]:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    for t in lib.turns():
        total[t["me"]] += len(words(t["text"]))
    print(f"{len(lib.data['calls'])} in the library. My words: {total[True]:,}. Their words: {total[False]:,}. "
          f"Labels: {len(lib.data['labels'])}.")
    for k, n in sorted(kinds.items()):
        print(f"  {k}: {n}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def command(name, fn, *args):
        c = sub.add_parser(name)
        c.set_defaults(fn=fn)
        for x in args:
            c.add_argument(x)
        return c

    c = command("init", cmd_init, "folder")
    c.add_argument("--me", required=True)
    c.add_argument("--also", action="append", default=[])
    command("speakers", cmd_speakers, "file")
    c = command("add", cmd_add, "folder", "file")
    c.add_argument("--date", required=True)
    c.add_argument("--kind", required=True)
    c.add_argument("--title", default="")
    c.add_argument("--is", dest="names", action="append", default=[])
    c.add_argument("--not-a-name", dest="not_names", action="append", default=[])
    c.add_argument("--solo", action="store_true")
    command("pending", cmd_pending, "folder", "transcripts")
    c = command("search", cmd_search, "folder")
    c.add_argument("words", nargs="+")
    c.add_argument("--mine", action="store_true")
    c.add_argument("--theirs", action="store_true")
    c.add_argument("--kind", default="")
    c.add_argument("--outdated", action="store_true")
    c.add_argument("--limit", type=int, default=8)
    c = command("show", cmd_show, "folder", "id")
    c.add_argument("--around", type=int, default=2)
    command("check", cmd_check, "folder", "draft")
    c = command("label", cmd_label, "folder", "id")
    c.add_argument("label", choices=["outdated", "unsure", "clear"])
    c.add_argument("--note", default="")
    command("remove", cmd_remove, "folder", "id").add_argument("--yes", action="store_true")
    command("build", cmd_build, "folder")
    command("status", cmd_status, "folder")
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
