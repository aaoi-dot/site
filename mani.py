import argparse, colorsys, fcntl, json, math, random, re, sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
K = {"design": 6, "code": 8}  # minimum differing fields vs every existing manifest (code includes the class names)
MAJOR, K_MAJOR = ("idea", "rule", "nav", "palette", "heading_font", "body_font", "signature"), 3  # the fields that set the look

# group | ten references
IDEAS = {d: r.split(", ") for d, r in (l.split(" | ") for l in """
maritime | tide chart, nautical almanac, ship's log, signal flag chart, coastal pilot guide, depth sounding sheet, knot board, lighthouse register, wind rose chart, sail plan
rail | timetable, departure board, route map, ticket stub, platform sign, track diagram, cargo container marking, fare table, junction plan, waybill
print | specimen sheet, proof sheet, type case diagram, letterpress poster, colophon page, imposition plan, galley proof, ink swatch book, broadsheet front page, ornament sheet
lab | lab notebook, periodic table, specimen jar label, titration record, spectrogram, sample log, microscope slide label, reagent catalog, assay report, culture plate grid
botany | field guide, herbarium sheet, seed packet, botanical plate, plant press record, garden plan, phenology calendar, pollination chart, seed catalog, community garden ledger
maps | survey sheet, contour map, star chart, compass rose, gazetteer index, benchmark log, orienteering map, map key, grid reference card, weather map
instruments | instrument panel, oscilloscope screen, synthesizer front panel, audio mixing console, barometer dial, flight instrument cluster, patch bay, level meter, control room console, slide rule
archive | museum label, archive box label, accession register, exhibition catalog, card catalog, finding aid, provenance record, conservation report, vitrine layout, inventory ledger
textiles | knitting pattern, weaving draft, embroidery sampler, sewing pattern envelope, quilt block diagram, dye recipe card, yarn label, tapestry cartoon, cross-stitch chart, loom card
architecture | blueprint, floor plan, elevation drawing, section drawing, construction specification sheet, door schedule, structural grid, carpentry detail, site plan, axonometric drawing
kitchen | recipe card, menu card, mise en place list, bakery board, spice rack label, fermentation log, tasting notes card, kitchen ticket, cookbook index, pantry inventory
music | sheet music, liner notes, setlist, tablature, festival lineup poster, record cover back, metronome chart, chord chart, rehearsal schedule, score cover
sport | scoreboard, standings board, tournament bracket, racing form guide, climbing topo, training log, race bib, archery score sheet, ski trail map, chess notation sheet
bureau | ledger, invoice, carbon-copy form, index card, punch card, rubber stamp sheet, memo pad, filing tab system, typewriter manual, telephone directory
computing | terminal session, punch tape, manual page, API reference sheet, circuit schematic, flowchart template, keycap set, firmware setup screen, component data sheet, network diagram
sky | almanac, weather station log, moon phase calendar, sky atlas, observatory logbook, cloud atlas, seismograph trace, sundial, comet ephemeris, eclipse chart
school | ruled school notebook, chalkboard lesson, flash card, textbook diagram, exam paper, report card, alphabet primer, graph paper workbook, wall chart, dictionary page
aviation | boarding pass, flight strip, airport wayfinding, bag tag, aeronautical chart, pilot checklist, ticket machine screen, road sign system, car dashboard, parking permit
pharmacy | prescription label, apothecary jar label, anatomy plate, eye chart, patient chart, dosage table, pill organizer, formulary, first aid card, triage tag
industry | safety signage, factory floor plan, pressure gauge label, pipe color code chart, machine nameplate, parts catalog, assembly instructions, hazard tape, shift roster board, spec plate
post | stamp sheet, airmail envelope, telegram, postcard back, postmark, parcel label, letterhead, customs declaration form, sealed envelope, sorting frame
games | board game rulebook, playing card, crossword grid, tarot layout, puzzle box instructions, scorepad, game piece set, dice table, jigsaw box, pinball playfield
geology | mineral chart, fossil record card, insect drawer label, bird migration log, specimen tray, geological column, shell catalog, tree ring sample, taxonomy key, butterfly case
market | stock ticker, bond certificate, bank passbook, price tag, auction catalog, exchange board, receipt roll, banknote guilloche, commodity chart, tally stick
stage | playbill, film slate, cue sheet, storyboard, script page, marquee lettering, ticket booth sign, credits roll, stage plot, call sheet
measure | watch dial, measuring tape, calendar page, stopwatch display, gauge block set, kitchen scale face, tide clock, perpetual calendar, timing chart, spirit level
signs | street sign, hospital wayfinding, enamel sign, neon sign, painted window lettering, exit sign system, campus map, gate signage, hand-painted sign, pictogram set
publishing | magazine contents page, newspaper classifieds, paperback cover, encyclopedia entry, zine, pulp magazine cover, annual report, almanac table, comic panel grid, footnoted essay
farm | seed drill log, crop rotation chart, farm gate sign, grain sack print, field boundary map, beehive record card, livestock show card, harvest calendar, irrigation plan, orchard plan
graphic | international style poster, workshop color exercise, constructivist poster, modular grid study, color field painting, op-art pattern, pictogram statistics chart, risograph print, halftone screen, concrete poetry
""".strip().splitlines())}

GROUP = {r: d for d, rs in IDEAS.items() for r in rs}


def opts(s):
    return [" ".join(x.split()) for x in s.split(",")]


DESIGN = {
    "rule": opts("""one oversized element per screen, strict baseline grid, content as numbered chapters, everything hung from one
        vertical axis, sections as full-width bands, narrow text columns with wide margins, a persistent index column, headings
        rotated into the margin, large hanging numerals, content in a ruled table structure, one color per section,
        asymmetric one-to-three split, strict centered symmetry, heavy rules between every block, overlapping layers,
        modular square grid, a running marginal note column, horizontal strips, display words as image, dense blocks
        then sudden emptiness, content as captioned plates, numbered margin footnotes, boxed panels like a form,
        staggered zigzag blocks, a fixed timeline beside one long scroll, extreme whitespace, type edge to edge,
        frames within frames, a diagonal axis, content as a list of entries, split screen fixed and scrolling,
        a sticky label per section, tabular figures everywhere, giant section numbers, entries stacked like an index file,
        text wrapped around a geometric shape, top-down reading like a ticket, the page as one folded sheet,
        spot color only on interactive elements, corner-anchored elements, alternating dense and sparse bands"""),
    "scale": [1.125, 1.2, 1.25, 1.333, 1.414, 1.5, 1.618],
    "base_px": [15, 16, 17, 18, 19, 20],
    "measure_ch": [45, 50, 55, 60, 65, 70, 75],
    "heading_case": opts("sentence, upper, lower, small caps, title"),
    "tracking": opts("tight, normal, wide, extra wide"),
    "palette": opts("mono, duotone, loud accent, dark, paper"),
    "hue": list(range(0, 360, 30)),
    "columns": [1, 2, 3, 4, 5, 6, 12],
    "asymmetry": [0, 1, 2, 3],
    "width": opts("full bleed, fixed max width, narrow fluid column, wide edge margins, offset column"),
    "nav": opts("""inline top bar, fixed side rail, index list at page foot, numbered contents at top, disclosure menu,
        full-screen popover menu, tab strip, breadcrumb with siblings, vertical links in the margin, fixed bottom bar,
        nav written as a sentence, sticky section index, corner button opening a dialog, folder tabs, table of pages with descriptions"""),
    "rhythm": opts("even, alternating, crescendo, sparse, dense, irregular"),
    "pages": [1, 2, 3, 4, 5, 6],
    "signature": opts("""scroll-driven progress indicator, pointer-following spotlight, variable weight shifting on scroll,
        marginal notes revealed on hover and focus, SVG line drawing on scroll, letter scramble on hover, stacking sticky sections,
        horizontal scrolling section, draggable slider driving a diagram, color set by time of day, theme toggle with transition,
        animated disclosure panels, generative SVG pattern reseeded on click, split-flap text change, slow marquee ticker,
        index rows expanding on hover, CSS parallax layers, cross-document view transitions, counters running when in view,
        diagram that zooms into detail, footnotes in popovers, scroll-snapped chapters, filterable grid that rearranges,
        highlighter drawn on scroll, color shifting section by section, sortable table, glossary in a dialog,
        typed terminal line, tilt following the pointer, cursor-trail drawing in SVG"""),
    "graphics": opts("generative SVG, typographic composition, CSS shapes, diagram, none"),
}
COPY = {
    "person": opts("we, I, you, impersonal"),
    "sentences": opts("short, mixed, long"),
    "formality": [1, 2, 3, 4, 5],
    "humor": opts("none, dry, warm"),
    "density": opts("sparse, medium, dense"),
    "writing_form": opts("""spec sheet, field notes, catalog entry, manifesto, letter, lab report, recipe, logbook, glossary,
        interview, FAQ, instruction manual, museum caption, essay, diary, press release, timetable notes, product label,
        lecture notes, almanac, pocket guide, encyclopedia entry, liner notes, changelog, a list of rules, case study,
        concert notes, field guide, briefing, specimen description, review, postcard, dialogue, inventory, report,
        proverbs, Q and A column, how-to card, obituary of a bad habit, open letter"""),
    "title_pattern": opts("page then trade, trade then page, page only, trade only on home, numbered page then trade"),
    "heading_style": opts("label, question, statement, noun phrase, numbered, imperative, fragment"),
    "cta_style": opts("trade verb imperative, question, noun, arrow label, full sentence, first-person verb"),
}
CODE = {
    "naming": opts("kebab, BEM, camel, SUIT style, kebab with layer prefixes"),
    "wrapper_depth": [0, 1, 2],
    # class names by role: all ordinary, the combination differs from site to site
    "page_class": opts("page, site, layout, shell"),
    "container_class": opts("container, wrap, inner, content, measure"),
    "header_class": opts("header, site header, masthead, topbar, banner"),
    "nav_class": opts("nav, menu, main nav, primary nav, site nav"),
    "section_class": opts("section, block, band, panel, region"),
    "heading_group_class": opts("section header, intro, heading, title group"),
    "item_class": opts("card, item, tile, entry, feature"),
    "button_class": opts("btn, button, cta, action, link button"),
    "footer_class": opts("footer, site footer, page footer, colophon"),
    "section_pattern": opts("heading then text, text beside a side panel, list of entries, one large statement, varies by section"),
    "section_element": opts("section, article, div, section with aria-labelledby"),
    "nav_markup": opts("ul, ul with classed items, plain links in nav"),
    "lists": opts("ul, ol, dl"),
    "headings": opts("one h1 then h2s, strict h1 to h3, hgroup with subtitle, header element per section"),
    "css_names": opts("style, styles, main, site, screen, base layout, base components, core components, layout typography, "
                      "base layout components, variables base layout, core layout theme"),
    "js_name": opts("main, site, script, app, scripts, index"),
    "folders": opts("flat, by type, assets, static, public"),
    "units": opts("rem, px, ch and rem, clamp mix, em"),
    "color_notation": opts("hex, rgb, hsl, oklch"),
    "custom_properties": opts("none, few, full scale"),
    "selectors": opts("classes, classes and elements, mixed"),
    "css_nesting": opts("flat, native nesting"),
    "property_order": opts("alphabetical, grouped by kind, layout first"),
    "indent": opts("2 spaces, 4 spaces, tabs"),
    "js": opts("none, signature only, small"),
    "js_style": opts("module, event delegation, small classes, data-attribute driven, plain functions"),
    "comments": opts("none, few"),
}
PAIRS = {"sans": ("serif", "mono"), "serif": ("sans", "mono"), "mono": ("sans", "serif"), "display": ("sans", "serif"), "hand": ("sans", "serif")}
ROLES = {  # strategy: role -> (lightness, chroma, hue offset); the first role is the background
    "mono": {"bg": (.97, .012, 0), "surface": (.92, .02, 0), "text": (.24, .03, 0), "muted": (.48, .03, 0), "accent": (.42, .1, 0)},
    "duotone": {"bg": (.94, .05, 0), "surface": (.88, .07, 0), "text": (.25, .09, 180), "muted": (.45, .07, 180), "accent": (.5, .16, 180)},
    "loud accent": {"bg": (.98, .004, 0), "surface": (.94, .006, 0), "text": (.18, .01, 0), "muted": (.46, .01, 0), "accent": (.6, .22, 0)},
    "dark": {"bg": (.17, .02, 0), "surface": (.23, .03, 0), "text": (.94, .01, 0), "muted": (.74, .02, 0), "accent": (.8, .15, 40)},
    "paper": {"bg": (.95, .03, None), "surface": (.91, .035, None), "text": (.25, .02, 0), "muted": (.47, .02, 0), "accent": (.5, .14, 0)},
}

USE = defaultdict(Counter)                  # field -> value -> count in the file
INDEX = {s: defaultdict(list) for s in K}   # section -> (field, value) -> [manifest numbers]
SIZE = [0]


# ---- balanced sampling

def pick(rng, field, values, slack=0):
    lo = min(USE[field][v] for v in values)
    return rng.choice([v for v in values if USE[field][v] <= lo + slack])


def least(rng, field, values, n):
    return sorted(set(values), key=lambda v: (USE[field][v], rng.random()))[:n]


def frozen(v):
    return tuple(sorted(v)) if isinstance(v, list) else v


def record(m):
    for s in ("design", "copy", "code"):
        for f, v in m[s].items():
            for x in (v if f == "idea" else [frozen(v)]):
                USE[f"{s}.{f}"][x] += 1
            if s in K:
                INDEX[s][f, frozen(v)].append(SIZE[0])
    if all(r in GROUP for r in m["design"]["idea"]):
        USE["idea groups"][tuple(sorted(GROUP[r] for r in m["design"]["idea"]))] += 1
    SIZE[0] += 1


def far_enough(m):
    for s, k in K.items():
        hits = Counter()
        for fv in m[s].items():
            hits.update(INDEX[s].get((fv[0], frozen(fv[1])), ()))
        if hits and max(hits.values()) > len(m[s]) - k:
            return False
    hits = Counter()
    for f in MAJOR:
        hits.update(INDEX["design"].get((f, frozen(m["design"][f])), ()))
    return not hits or max(hits.values()) <= len(MAJOR) - K_MAJOR


# ---- color: OKLCH -> sRGB, WCAG AA against the background roles

def linear(L, C, H):
    a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    l, m, s = ((L + x * a + y * b) ** 3 for x, y in ((.3963377774, .2158037573), (-.1055613458, -.0638541728), (-.0894841775, -1.291485548)))
    return (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
            -.0041960863 * l - .7034186147 * m + 1.707614701 * s)


def in_gamut(L, C, H):
    while C > 0 and not all(-1e-4 <= v <= 1.0001 for v in linear(L, C, H)):
        C -= .005
    return L, max(C, 0), H % 360


def contrast(c1, c2):
    y1, y2 = (sum(w * min(max(v, 0), 1) for w, v in zip((.2126, .7152, .0722), linear(*c))) for c in (c1, c2))
    return (max(y1, y2) + .05) / (min(y1, y2) + .05)


def fmt(c, notation):
    rgb = [round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)) for v in (min(max(v, 0), 1) for v in linear(*c))]
    if notation == "hex":
        return "#%02x%02x%02x" % tuple(rgb)
    if notation == "rgb":
        return "rgb(%d %d %d)" % tuple(rgb)
    if notation == "hsl":
        h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb))
        return f"hsl({h * 360:.0f} {s * 100:.0f}% {l * 100:.0f}%)"
    return f"oklch({c[0] * 100:.1f}% {c[1]:.3f} {c[2]:.0f})"


def palette(rng, strategy, hue, notation):
    out = {}
    for role, (L, C, dh) in ROLES[strategy].items():
        c = in_gamut(min(max(L + rng.uniform(-.03, .03), 0), 1), C * rng.uniform(.8, 1.2), (85 if dh is None else hue + dh) + rng.uniform(-8, 8))
        if role not in ("bg", "surface"):  # foregrounds: move away from the background until AA (4.5, with rounding margin)
            step = -.01 if out["bg"][0] > .5 else .01
            while min(contrast(c, out["bg"]), contrast(c, out["surface"])) < 4.7 and 0 < c[0] < 1:
                c = in_gamut(c[0] + step, c[1], c[2])
        out[role] = c
    return {r: fmt(c, notation) for r, c in out.items()}


# ---- one manifest

def make(rng, fonts, slack):
    p = lambda s, f, vals: pick(rng, f"{s}.{f}", vals, slack)
    refs = least(rng, "design.idea", list(GROUP), 40)
    first = rng.choice(refs[:1 + slack])
    dom1 = GROUP[first]
    pair = lambda r: USE["idea groups"][tuple(sorted((dom1, GROUP[r])))]  # least-used pair of groups first
    second = rng.choice(sorted((r for r in refs if GROUP[r] != dom1), key=lambda r: (pair(r), rng.random()))[:1 + slack])

    d = {"idea": sorted([first, second])}
    d["heading_font"] = p("design", "heading_font", list(fonts))
    d["body_font"] = p("design", "body_font", [f for f, e in fonts.items() if e["category"] in PAIRS[fonts[d["heading_font"]]["category"]]])
    d.update({f: p("design", f, v) for f, v in DESIGN.items()})
    c = {f: p("code", f, v) for f, v in CODE.items()}
    if c["wrapper_depth"] < 2:  # no wrapper element, no class for it
        c["page_class"] = "none"
    if c["wrapper_depth"] < 1:
        c["container_class"] = "none"
    if c["js"] == "none":
        c["js_style"] = c["js_name"] = "none"
    m = {"design": d, "copy": {f: p("copy", f, v) for f, v in COPY.items()}, "code": c}
    m["palette"] = palette(rng, d["palette"], d["hue"], c["color_notation"])
    m["fonts"], m["files"] = files(rng, fonts, d, c)
    return m


WEIGHTS = {100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold", 900: "Black"}
DIRS = {"flat": ("", "", ""), "by type": ("css/", "js/", "fonts/"), "assets": ("assets/css/", "assets/js/", "assets/fonts/"),
        "static": ("static/",) * 3, "public": ("public/css/", "public/js/", "public/fonts/")}


def cased(words, naming):
    """Real-world file names: the font family styled by the naming convention (abbreviated names are for classes only)."""
    words = [w for w in words if w]
    if naming == "camel":
        return words[0].lower() + "".join(w.capitalize() for w in words[1:])
    return ("" if naming == "single word" else "-").join(w.lower() for w in words)


def files(rng, fonts, d, c):
    """Ordinary names: stylesheets by role, fonts by family and weight, folders from common layouts."""
    css_dir, js_dir, font_dir = DIRS[c["folders"]]
    chosen = {}
    for role, fid, want in (("heading", d["heading_font"], [rng.choice([400, 500, 600, 700, 800, 900])]), ("body", d["body_font"], [400, 700])):
        normal = [f for f in fonts[fid]["files"] if f["style"] == "normal"] or fonts[fid]["files"]
        for w in want:
            f = min(normal, key=lambda f: 0 if f["weight"][0] <= w <= f["weight"][1] else min(abs(w - x) for x in f["weight"]))
            lo, hi = f["weight"]
            name = cased(fonts[fid]["family"].split() + ["Variable" if lo != hi else WEIGHTS.get(lo, str(lo))], c["naming"])
            entry = chosen.setdefault(f["file"], {"family": fonts[fid]["family"], "roles": [], "weight": f"{lo} {hi}",
                                                  "src": f["file"], "path": f"{font_dir}{name}.woff2"})
            entry["roles"].append(f"{role} {max(lo, min(w, hi))}")
    out = {"css": [f"{css_dir}{n}.css" for n in c["css_names"].split()]}
    if c["js"] != "none":
        out["js"] = f"{js_dir}{c['js_name']}.js"
    return list(chosen.values()), out


# ---- file

def main(argv=None):
    ap = argparse.ArgumentParser(description="Append v2 design manifests to manifest.jsonl.")
    ap.add_argument("--count", type=int, required=True)
    ap.add_argument("--out", type=Path, default=HERE / "manifest.jsonl")
    ap.add_argument("--seed", type=int)
    args = ap.parse_args(argv)
    try:
        fonts = json.loads((HERE / "fonts" / "index.json").read_text())
    except FileNotFoundError:
        sys.exit("fonts/index.json missing: run `python fonts.py fetch` once")
    rng = random.Random(args.seed)
    args.out.touch()
    with open(args.out, "r+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)  # one writer at a time; others wait
        names = set()
        for line in f:
            if line.strip():
                rec = json.loads(line)
                if "fonts" not in rec["content_manifest"]:
                    sys.exit(f"{args.out} holds v1 manifests; move it aside first")
                names.add(rec["name"])
                record(rec["content_manifest"])
        for _ in range(args.count):
            for attempt in range(400):
                m = make(rng, fonts, slack=attempt // 25)
                if far_enough(m):
                    break
            else:
                sys.exit("could not find a manifest far enough from the existing ones; lower K or add values")
            name = "-".join(re.sub(r"[^a-z0-9]+", "-", r.lower()).strip("-") for r in m["design"]["idea"]) + "-%04x" % rng.getrandbits(16)
            while name in names:
                name = name[:-4] + "%04x" % rng.getrandbits(16)
            names.add(name)
            record(m)
            gen = datetime.now(timezone.utc).isoformat(timespec="seconds")
            f.write(json.dumps({"name": name, "generated": gen, "content_manifest": m}, ensure_ascii=False) + "\n")
            print(f"  {name}: {' + '.join(m['design']['idea'])}; {m['design']['rule']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
