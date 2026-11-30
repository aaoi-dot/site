#!/usr/bin/env python3
"""site.py: domain + theme + one v2 manifest -> a plain HTML/CSS/JS site in out/<domain>/.

    python site.py --domain statpoint.co.uk --theme "API for web statistics, small family-run business" [--notes ...] [--yes]
    python site.py --domain statpoint.co.uk     # resume an unfinished site

Steps (each saved, so a run can stop and resume):
  1. brief   theme + manifest -> business facts, pages, design brief   (brief.json; one optional question)
  2. copy    brief + voice -> every page's words                        (content.md)
  3. build   first call: CSS (+ JS) + home page; then one call per page
  4. finish  local: fonts subset in, comments stripped per manifest, links checked (build.json when done)
"""
import argparse, itertools, json, os, posixpath, random, re, sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
MODELS = os.environ.get("SITE_MODEL", "claude-opus-5-5").split(",")  # one per site, at random; endpoint and key: OPENAI_BASE_URL, OPENAI_API_KEY
STEPS = {"brief": ("low", 6_000), "copy": ("medium", 16_000), "build": ("medium", 16_000)}  # effort, max output tokens
ATTEMPTS = 3
MANIFESTS = HERE / "manifest.jsonl"
OUT = HERE / "out"
FONTS = HERE / "fonts"

RULES = """Hard rules:
- No names of people, businesses, products or places; people appear by role only. The wordmark is the trade itself.
- No prices, dates, addresses, contact details or statistics presented as real."""

BRIEF_SYSTEM = f"""You are the art director for one small website. You get a domain name, a theme and a design manifest. \
The manifest has already made every visual choice; interpret it for this business, never replace it.
Return JSON:
- wordmark: the trade, in a few words.
- what, audience: one sentence each. offerings: three to six short items.
- pages: exactly the number given; the first has id "index"; ids are short lowercase slugs; each has a title and a one-line purpose.
- design_brief: about 250 words that turn the two references and the compositional rule into concrete decisions on type, \
layout, color use, graphics and motion for this business. Be specific to this site.
- first_screen: what a visitor sees first, in one or two sentences.
- signature_moment: where and how the signature interaction appears, and why it fits.
{RULES}"""

COPY_SYSTEM = f"""You write every word of one small website: headings, body, navigation labels, buttons, form labels, \
footer lines and the page titles. Follow the voice exactly: person, sentence length, formality (1 casual to 5 formal), \
humor, density, and the kind of writing to borrow from. Write for this business only; avoid generic marketing language.
{RULES}
- No stock phrases such as "Get started", "Learn more" or "All rights reserved". Calls to action use verbs from the trade.
Output Markdown only: a "## page: <id>" line for each page in the order given, then that page's copy. \
Mark where each block sits with a short [bracketed note] for the designer."""

BUILD_SYSTEM = f"""You hand-build a website in plain HTML, CSS and a little JavaScript, to the standard of the best \
design studios, with no images. You get a design brief, a manifest and the copy. The manifest has made every visual \
and code choice: carry each one out exactly instead of your usual habits.
{RULES}
- Works offline: no external URLs, CDNs, libraries or frameworks. Fonts only through @font-face with the files given.
- Link only to the pages and files listed, by their exact paths.
- Class names: use the names the code recipe gives for each role, in its naming convention. Name everything else \
plainly after what it is, as a careful developer would. Ordinary names are fine; odd ones are not.
- Ordinary page structure: header, then main, then footer. The manifest's choices vary the layout within that.
- No reset or library files, no global "*" reset or global reduced-motion block, and no stock UI phrases.
- Prefer native HTML: details, dialog, the popover attribute and CSS scroll features before JavaScript. Any JavaScript \
follows the manifest's JS style.
- Accessible: landmarks, visible focus, labeled controls, the palette as given (it passes WCAG AA), motion honoring \
prefers-reduced-motion where it is used.
- Use the copy as written; the [bracketed notes] are placement hints, not text.
Output every file as
=== FILE: <path> ===
<contents>
=== END FILE ===
and nothing else."""


class BadOutput(Exception):
    pass


def obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


STR = {"type": "string"}
BRIEF_SCHEMA = obj(wordmark=STR, what=STR, audience=STR, offerings={"type": "array", "items": STR},
                   pages={"type": "array", "items": obj(id=STR, title=STR, purpose=STR)},
                   design_brief=STR, first_screen=STR, signature_moment=STR)


# ---- state and manifest

def load(p, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def save(p, data):
    p.write_text(data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pick(requested):
    """The manifest asked for, or a random one from the file."""
    rows = {r["name"]: r["content_manifest"] for r in map(json.loads, filter(str.strip, MANIFESTS.open(encoding="utf-8")))}
    name = requested or random.choice(list(rows))
    if name not in rows or "fonts" not in rows[name]:
        sys.exit(f"no v2 manifest called {name} in {MANIFESTS}")
    return name, rows[name]


# ---- model calls

def call(model, step, system, user, check, schema=None):
    from openai import OpenAI
    effort, max_tokens = STEPS[step]
    fmt = {"response_format": {"type": "json_schema", "json_schema": {"name": step, "schema": schema, "strict": True}}} if schema else {}
    client = OpenAI(max_retries=4)
    for n in range(1, ATTEMPTS + 1):
        text, finish = [], None
        for chunk in client.chat.completions.create(
                model=model, max_tokens=max_tokens, reasoning_effort=effort, stream=True, **fmt,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}]):
            for c in chunk.choices:
                text.append(c.delta.content or "")
                finish = c.finish_reason or finish
        try:
            if finish != "stop":
                raise BadOutput(f"stopped: {finish}")
            return check("".join(text))
        except (BadOutput, ValueError, KeyError, TypeError) as e:
            print(f"  {step}: attempt {n} unusable: {e}")
    sys.exit(f"{step} failed after {ATTEMPTS} attempts; run again to retry")


# ---- prompts

def lines(d):
    return "\n".join(f"- {k.replace('_', ' ')}: {', '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in d.items())


def design_text(m):
    fam = {f["src"].split("/")[0]: f["family"] for f in m["fonts"]}
    d = dict(m["design"], heading_font=fam[m["design"]["heading_font"]], body_font=fam[m["design"]["body_font"]])
    return f"Design:\n{lines(d)}\nPalette (roles):\n{lines(m['palette'])}"


def page_file(pid):
    return "index.html" if pid == "index" else f"{pid}.html"


def build_spec(m, brief):
    fonts = "\n".join(f"- {f['path']}: font-family {f['family']}, font-weight {f['weight']}, used for {', '.join(f['roles'])}"
                      for f in m["fonts"])
    pages = "\n".join(f"- {page_file(p['id'])}: {p['title']} ({p['purpose']})" for p in brief["pages"])
    js = m["files"].get("js", "none")
    return (f"Wordmark: {brief['wordmark']}\nDesign brief: {brief['design_brief']}\nFirst screen: {brief['first_screen']}\n"
            f"Signature moment: {brief['signature_moment']}\n\n{design_text(m)}\n\nCode recipe:\n{lines(m['code'])}\n"
            f"\nFont files (woff2, already in place):\n{fonts}\n"
            f"Stylesheets: {', '.join(m['files']['css'])}\nScript: {js}\nPages:\n{pages}")


# ---- output checks

FILE_RE = re.compile(r"^=== FILE: (.+?) ===\s*\n(.*?)\n=== END FILE ===\s*$", re.S | re.M)
REF_RE = re.compile(r"""(?<![\w-])(?:href|src|action|poster)\s*=\s*["']([^"']*)|url\(\s*["']?([^"')]+)|@import\s+["']([^"']+)""")


def bad_links(files, known):
    bad = []
    for path, body in files.items():
        bad += [u for u in re.findall(r"(?:https?:)?//[\w-]+\.[\w.-]+[^\s\"'<>)]*", body) if "www.w3.org" not in u]
        for ref in (next(g for g in grp if g) for grp in REF_RE.findall(body)):
            ref = ref.strip().split("#")[0].split("?")[0]
            if not ref or ref.startswith("data:"):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), ref.lstrip("/") if ref.startswith("/") else ref))
            if re.match(r"[a-z]+:", ref) or ref.startswith("//") or (target if target not in (".", "") else "index.html") not in known:
                bad.append(f"{path} -> {ref}")
    return bad


def files_check(expected, known):
    def check(text):
        files = {p.strip().lstrip("/"): b for p, b in FILE_RE.findall(text)}
        if set(files) - expected or expected - set(files):
            raise BadOutput(f"expected exactly {sorted(expected)}, got {sorted(files)}")
        if bad := bad_links(files, known):
            raise BadOutput("external or broken links: " + ", ".join(bad[:8]))
        return files
    return check


# ---- finish (local, this site only)

COMMENTS = {".html": r"<!--(?!\[).*?-->", ".css": r"/\*.*?\*/", ".js": r"/\*.*?\*/|^[ \t]*//[^\n]*\n"}


def finish(d, m):
    from fontTools import subset
    site = {str(p.relative_to(d)): p for p in d.rglob("*") if p.suffix in COMMENTS}
    keep = 0 if m["code"]["comments"] == "none" else 3
    for p in site.values():
        n = itertools.count()
        body = re.sub(COMMENTS[p.suffix], lambda x: x[0] if next(n) < keep else "", p.read_text(encoding="utf-8"), flags=re.S | re.M)
        p.write_text(body, encoding="utf-8")
    text = "".join(p.read_text(encoding="utf-8") for p in site.values()) + "".join(map(chr, range(32, 127)))
    for f in m["fonts"]:
        dest = d / f["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        opt = subset.Options()
        opt.flavor, opt.layout_features = "woff2", ["*"]
        font = subset.load_font(FONTS / f["src"], opt)
        sub = subset.Subsetter(opt)
        sub.populate(text=text)
        sub.subset(font)
        subset.save_font(font, dest, opt)
        fid = f["src"].split("/")[0]
        (dest.parent / f"OFL-{fid}.txt").write_bytes((FONTS / fid / "OFL.txt").read_bytes())
    known = {str(p.relative_to(d)) for p in d.rglob("*") if p.is_file()}
    if bad := bad_links({k: p.read_text(encoding="utf-8") for k, p in site.items()}, known):
        sys.exit("finish: external or broken links:\n  " + "\n  ".join(bad))


# ---- main

def main(argv=None):
    ap = argparse.ArgumentParser(description="Build a website from a domain, a theme and a v2 manifest.")
    ap.add_argument("--domain", required=True)
    ap.add_argument("--theme")
    ap.add_argument("--notes")
    ap.add_argument("--manifest", help="use this manifest instead of a random one")
    ap.add_argument("--yes", action="store_true", help="no question after the brief")
    args = ap.parse_args(argv)
    domain = re.sub(r"^[a-z]+://|^www\.|/.*$", "", args.domain.strip().lower())
    d = OUT / domain
    d.mkdir(parents=True, exist_ok=True)
    sp = d / "site.json"
    st = load(sp) or {"domain": domain, "theme": args.theme, "notes": args.notes or ""}
    if not st["theme"]:
        sys.exit("--theme is needed for a new site")
    st.setdefault("model", random.choice(MODELS).strip())
    if "manifest" not in st:
        st["manifest"], m = pick(args.manifest)
        save(d / "manifest.json", m)
        save(sp, st)
    m = json.loads(json.dumps(load(d / "manifest.json")).replace("{site}", domain.split(".")[0]))
    ask = not args.yes and sys.stdin.isatty()

    # 1. brief
    n_pages = m["design"]["pages"]
    while not (brief := load(d / "brief.json")):
        def check(text):
            b = json.loads(text)
            ids = [p["id"] for p in b["pages"]]
            if len(ids) != n_pages or ids[0] != "index" or len(set(ids)) != len(ids) or not all(re.fullmatch(r"[a-z0-9-]+", i) for i in ids):
                raise BadOutput(f"pages must be {n_pages} unique slugs starting with index, got {ids}")
            return b
        user = (f"Domain: {domain}\nTheme: {st['theme']}\nNotes from staff: {st['notes'] or 'none'}\nPages: {n_pages}\n\n"
                f"{design_text(m)}\nCopy voice (for context): {m['copy']['writing_form']}, {m['copy']['person']}")
        b = call(st["model"], "brief", BRIEF_SYSTEM, user, check, BRIEF_SCHEMA)
        if ask:
            print(f"\n  {b['wordmark']}: {b['what']}\n  for {b['audience']}\n  offers: {'; '.join(b['offerings'])}\n"
                  f"  pages: {', '.join(p['id'] for p in b['pages'])}\n  idea: {' + '.join(m['design']['idea'])}; {m['design']['rule']}")
            a = input("  Enter to accept, r to regenerate, or type a note and regenerate: ").strip()
            if a:
                st["notes"] += "" if a.lower() == "r" else f" {a}"
                save(sp, st)
                continue
        save(d / "brief.json", b)

    # 2. copy
    if not (d / "content.md").exists():
        def check(text):
            missing = [p["id"] for p in brief["pages"] if not re.search(rf"^## page: {re.escape(p['id'])}\s*$", text, re.M)]
            if missing:
                raise BadOutput(f"missing pages {missing}")
            return text.strip() + "\n"
        facts = {k: brief[k] for k in ("wordmark", "what", "audience", "offerings", "pages")}
        user = (f"Business: {json.dumps(facts, ensure_ascii=False)}\nNotes from staff: {st['notes'] or 'none'}\n"
                f"Design brief: {brief['design_brief']}\nFirst screen: {brief['first_screen']}\n"
                f"Signature moment: {brief['signature_moment']}\n\nVoice:\n{lines(m['copy'])}")
        save(d / "content.md", call(st["model"], "copy", COPY_SYSTEM, user, check))
    copy = dict(re.findall(r"^## page: (\S+)\s*\n(.*?)(?=^## page: |\Z)", (d / "content.md").read_text(encoding="utf-8"), re.S | re.M))

    # 3. build
    spec = build_spec(m, brief)
    known = {page_file(p["id"]) for p in brief["pages"]} | set(m["files"]["css"]) | {f["path"] for f in m["fonts"]}
    known |= {m["files"]["js"]} if "js" in m["files"] else set()
    for p in brief["pages"]:
        name = page_file(p["id"])
        if (d / name).exists():
            continue
        if name == "index.html":
            expected = {name, *m["files"]["css"], *([m["files"]["js"]] if "js" in m["files"] else [])}
            outline = "\n".join(f"- {page_file(q['id'])}: " + "; ".join(dict.fromkeys(re.findall(r"\[([^\]]+)\]", copy.get(q["id"], ""))))
                                for q in brief["pages"][1:])
            task = (f"Write {', '.join(sorted(expected))}. The stylesheets must serve every page listed; "
                    "this call writes the home page only." + (f"\nThe other pages' blocks, which the stylesheets must also style:\n{outline}" if outline else ""))
        else:
            expected = {name}
            css = "\n".join(f"--- {c} ---\n{(d / c).read_text(encoding='utf-8')}" for c in m["files"]["css"])
            home = (d / "index.html").read_text(encoding="utf-8")
            chrome = re.sub(r"<main\b.*</main>", "<main>…</main>", home, flags=re.S)
            task = (f"The stylesheets, script and home page already exist. Write only {name}, reusing their classes and the "
                    f"home page's head, navigation and footer. Add a small <style> block only for anything truly missing.\n"
                    f"Stylesheets:\n{css}\nHome page outside <main>:\n{chrome}")
        user = f"{spec}\n\n{task}\n\nCopy for {name}:\n{copy.get(p['id'], '')}"
        for rel, body in call(st["model"], "build", BUILD_SYSTEM, user, files_check(expected, known)).items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(body.rstrip() + "\n", encoding="utf-8")
        print(f"  built {name}")

    # 4. finish
    finish(d, m)
    save(d / "build.json", {"domain": domain, "manifest": st["manifest"], "model": st["model"],
                            "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "files": sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file())})
    print(f"{domain}: done in {d}/")


if __name__ == "__main__":
    main()

