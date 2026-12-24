#!/usr/bin/env python3
"""Draws the station: departure board, live train, network map, ticket.

Runs in GitHub Actions. Python standard library only.
Edit the SETTINGS block, push, and everything redraws itself.
The drawings land in assets/, which the workflow publishes to the "output" branch.
"""
import base64, json, os, random, re, time, urllib.request
from pathlib import Path

# ───────────────────────── SETTINGS ─────────────────────────
NAME = ("ABBAS", "HELLO")          # both 5 letters: the board flips between them
PLACE, LAT, LON = "Olten", 47.35, 7.90
TICKET_TITLE = "Board the train"   # issue title that counts as a ticket
BLOCK_LABEL = "offboard"           # put this label on an issue to remove a passenger

# colour, (destination, status), (flip side, flip side) - max 18 and 10 characters
BOARD = [
    ("#F2B632", ("SMART TRASH", "2ND PLACE"),        ("PREDICTS FULL BINS", "HACKATHON")),
    ("#F2B632", ("ATLAS", "TRY IT"),                  ("SEARCH ALL WINDOWS", "POWERSHELL")),
    ("#4FA37E", ("NAV TO BC", "AT WORK"),            ("OLD CODE NEW CLOUD", "AL + C/AL")),
    ("#4FA37E", ("EBICS BANKING", "AT WORK"),        ("TALKS TO BANKS", "RSA + X509")),
    ("#E4683A", ("PRIVATE MESSENGER", "PLANNED"),    ("NOBODY ELSE READS", "ENCRYPTED")),
    ("#5B9BC8", ("MACHINE LEARNING", "BOARDING"),    ("MATHS FIRST", "LEARNING")),
    ("#5B9BC8", ("CYBERSECURITY", "NEXT STOP"),      ("BREAK IT TO FIX IT", "CURIOUS")),
]
# ─────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
SANS = "'Helvetica Neue',Helvetica,Arial,sans-serif"
INK, CREAM, SPRUCE, OCHRE, RED = "#10201D", "#F4ECD8", "#1F5A4C", "#F2B632", "#E4683A"
SEATS = 32
CALM = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def svg(w, h, label, css, body, x=0):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="{x} 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{esc(label)}">'
            f'<style>text{{font-family:{SANS}}}{css}{CALM}</style>'
            f'<defs><clipPath id="frame"><rect x="{x}" width="{w}" height="{h}" rx="14"/></clipPath></defs>'
            f'<g clip-path="url(#frame)">{body}</g></svg>\n')


# ───────────── 1. departure board ─────────────
def board():
    rnd = random.Random(7)
    glyphs = "ABCDEFGHIKLMNOPRSTUVWZ0123456789"
    n = 6  # flaps that rattle past before a letter lands

    def cell(x, y, w, h, a, b, size, delay, color):
        o = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="#1C332E"/>'
        if (a, b) != (" ", " "):
            chars = [a] + [rnd.choice(glyphs) for _ in range(n)] + [b] + [rnd.choice(glyphs) for _ in range(n)]
            spans = "".join(f'<tspan x="{w/2:g}" y="{i*h + h/2 + size*.355:.1f}">{esc(c)}</tspan>'
                            for i, c in enumerate(chars) if c != " ")
            o += (f'<svg x="{x}" y="{y}" width="{w}" height="{h}"><text class="f{h}" font-size="{size}" '
                  f'fill="{color}" style="animation-delay:{delay:.2f}s">{spans}</text></svg>')
        return o + f'<path d="M{x} {y+h/2:g}h{w}" stroke="{INK}" stroke-width="1"/>'

    def frames(h):
        k = ["0%{transform:translateY(0)}"]
        for start, first in ((46, 1), (96, n + 2)):
            for j in range(n + 1):
                idx = (first + j) % (2 * n + 2)
                k.append(f"{start + j*.5:g}%{{transform:translateY({-idx*h}px)}}")
        return (f"@keyframes k{h}{{{''.join(k)}100%{{transform:translateY(0)}}}}"
                f".f{h}{{animation:k{h} 15s step-end infinite;text-anchor:middle;font-weight:700}}")

    W, H, b = 860, 140 + 49 * len(BOARD), []
    b.append(f'<rect width="{W}" height="{H}" fill="{INK}"/>')
    for i, (p, q) in enumerate(zip(*NAME)):
        b.append(cell(30 + i * 54, 28, 50, 68, p, q, 50, i * .09, CREAM))
    b.append(f'<text x="830" y="57" text-anchor="end" font-size="25" font-weight="700" fill="{CREAM}">Departures</text>'
             f'<text x="830" y="87" text-anchor="end" font-size="21" fill="#9DB5AC">Abfahrten</text>')
    for r, (color, front, back) in enumerate(BOARD):
        y = 122 + r * 49
        b.append(f'<circle cx="48" cy="{y+20}" r="18" fill="{color}"/><text x="48" y="{y+27}" text-anchor="middle" '
                 f'font-size="20" font-weight="700" fill="{INK}">{r+1}</text>')
        for col, (width, x0, ink) in enumerate(((18, 80, CREAM), (10, 576, OCHRE))):
            p, q = front[col].ljust(width)[:width], back[col].ljust(width)[:width]
            for i in range(width):
                pos = i + (18 if col else 0)
                b.append(cell(x0 + i * 25.6, y, 23.6, 40, p[i], q[i], 25, r * .22 + pos * .035, ink))
    text = "Departure board. " + ". ".join(f"{f[0].title()}: {f[1].lower()}" for _, f, _ in BOARD)
    return svg(W, H, text, frames(68) + frames(40), "".join(b))


# ───────────── 2. the train ─────────────
SKY = {  # sky top, sky bottom, far peak, far shade, hill, tree, ground, glass
    "day":   ("#8CC4D6", "#E6EFDC", "#7C9CA6", "#66858F", "#6FA287", "#2F6B57", "#CDBE95", "#BFDDE0"),
    "night": ("#0F1D36", "#33476B", "#3A4A69", "#2D3B57", "#1F3A42", "#12282C", "#2A3239", "#FFD98A"),
}


def scene(weather, crew, driver, phone=False):
    """The phone version is the same drawing, cropped to the engine and the front carriage."""
    kind, night = weather["kind"], not weather["day"]
    top, bot, far, shade, hill, tree, ground, glass = SKY["night" if night else "day"]
    if kind != "clear" and not night:
        top, bot = "#A3B5BB", "#DDE2DC"
    snow = kind == "snow"
    if snow:
        hill, ground = ("#8FA3B5", "#A9B7C4") if night else ("#E9EFEE", "#F6F7F2")
    W, H, rnd, b = 860, 350, random.Random(4), []

    def loop(cls, art):
        return (f'<defs><g id="{cls}">{art}</g></defs><g class="{cls}">' +
                "".join(f'<use href="#{cls}" xlink:href="#{cls}" x="{x}"/>' for x in (-860, 0, 860)) + "</g>")

    b.append(f'<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{bot}"/>'
             f'</linearGradient></defs><rect width="{W}" height="{H}" fill="url(#sky)"/>')
    if night and kind in ("clear", "cloud"):
        b += [f'<circle cx="{rnd.randint(0,W)}" cy="{rnd.randint(4,110)}" r="{rnd.choice((.8,1.1,1.6))}" fill="#fff" opacity=".8"/>' for _ in range(60)]
    if kind in ("clear", "cloud"):
        b.append(f'<circle cx="560" cy="62" r="26" fill="{CREAM if night else OCHRE}"/>' +
                 (f'<circle cx="549" cy="55" r="23" fill="{top}"/>' if night else ""))

    art = ""
    for x, h, w in ((60, 118, 120), (430, 126, 135), (250, 150, 150), (590, 104, 110), (735, 146, 150)):
        y, base = 232 - h, 232
        art += (f'<path d="M{x-w} {base}L{x} {y}L{x+w} {base}z" fill="{far}"/><path d="M{x} {y}L{x+w} {base}H{x+w*.12:g}L{x-w*.1:g} {y+h*.5:g}z" fill="{shade}"/>'
                f'<path d="M{x} {y}L{x+w*.3:g} {y+h*.3:g}L{x+w*.13:g} {y+h*.24:g}L{x+w*.02:g} {y+h*.36:g}L{x-w*.12:g} {y+h*.23:g}L{x-w*.27:g} {y+h*.27:g}z" fill="{"#C9D4E4" if night else "#FBFAF4"}"/>')
    b.append(loop("peaks", art))
    b.append(loop("hills", f'<path d="M0 214C90 176 170 178 260 206S430 236 520 200S740 172 860 214V300H0z" fill="{hill}"/>'))
    art = ""
    for _ in range(17):
        x, s = rnd.randint(10, 850), rnd.uniform(.8, 1.35)
        for k in range(3):
            yy, ww = 262 - (18 + k * 15) * s, (17 - k * 4) * s
            art += f'<path d="M{x-ww:.1f} {yy+15*s:.1f}L{x} {yy-9*s:.1f}L{x+ww:.1f} {yy+15*s:.1f}z" fill="{tree}"/>'
            if snow:
                art += f'<path d="M{x-ww*.45:.1f} {yy+2*s:.1f}L{x} {yy-9*s:.1f}L{x+ww*.45:.1f} {yy+2*s:.1f}z" fill="#fff" opacity=".9"/>'
    b.append(loop("trees", art))
    b.append(f'<rect y="256" width="{W}" height="94" fill="{ground}"/>')
    mast = "#0B1417" if night else "#41504E"
    b.append(loop("masts", "".join(f'<path d="M{x} 300V112M{x} 122h34M{x} 140L{x+26} 122" stroke="{mast}" stroke-width="4" fill="none"/>' for x in (120, 550))))
    b.append(f'<path d="M0 122H{W}" stroke="{mast}" stroke-width="1.6"/>')
    if kind in ("cloud", "rain", "snow"):
        c = "#5B6A85" if night else "#F7F6F0"
        b.append(loop("clouds", "".join(f'<g transform="translate({x} {y})" fill="{c}" opacity=".88"><circle r="17"/><circle cx="23" cy="-9" r="22"/><circle cx="49" r="16"/><rect x="-10" y="0" width="66" height="16" rx="8"/></g>' for x, y in ((90, 72), (400, 88), (640, 66)))))

    if kind == "fog":
        b.append(f'<rect y="90" width="{W}" height="180" fill="{"#8793A8" if night else "#F3F3EE"}" opacity=".42"/>')

    # train ------------------------------------------------------------
    faces, t = [], []
    lit = "#FFD98A" if night else glass

    def window(x, y, w, h, person, k):
        o = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{lit}"/>'
        if person:
            cx, cy, r = x + w / 2, y + h - w / 2 - 1, w / 2 - 1.5
            faces.append(f'<clipPath id="p{k}"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>')
            pic = person.get("avatar")
            o += (f'<image href="{pic}" xlink:href="{pic}" x="{cx-r}" y="{cy-r}" width="{2*r}" height="{2*r}" clip-path="url(#p{k})"/>' if pic else
                  f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{(RED, SPRUCE, "#3F7FAE", "#8A4F7D")[sum(map(ord, person["login"])) % 4]}"/>'
                  f'<text x="{cx}" y="{cy+5}" text-anchor="middle" font-size="14" font-weight="700" fill="#fff">{esc(person["login"][0].upper())}</text>')
            o += f'<title>{esc(person["login"])}</title>'
        return f"<g>{o}</g>"

    def wheel(x):
        return (f'<circle cx="{x}" cy="306" r="12" fill="#26302F"/><g transform="translate({x} 306)"><path class="spin" '
                f'd="M-9 0H9M0-9V9" stroke="#8A9896" stroke-width="2.5"/></g>')

    show = crew[-SEATS:][::-1]          # newest passenger sits nearest the driver
    k = 0
    for x0 in (336, 28):
        t.append(f'<rect x="{x0-10}" y="276" width="14" height="10" fill="#26302F"/>'
                 f'<rect x="{x0}" y="168" width="296" height="130" rx="10" fill="{CREAM}"/>'
                 f'<path d="M{x0} 256h296v32a10 10 0 0 1-10 10H{x0+10}a10 10 0 0 1-10-10z" fill="{SPRUCE}"/>'
                 f'<rect x="{x0}" y="256" width="296" height="6" fill="{OCHRE}"/><rect x="{x0+8}" y="163" width="280" height="8" rx="4" fill="#B9B29C"/>')
        for i in range(7, -1, -1):
            for y in (177, 217):
                t.append(window(x0 + 11 + i * 35, y, 29, 33, show[k] if k < len(show) else None, k))
                k += 1
        t += [wheel(x) for x in (x0 + 40, x0 + 72, x0 + 224, x0 + 256)]
    t.append(f'<path d="M690 168l-16-22 26-23M674 146h0" stroke="#26302F" stroke-width="3.5" fill="none" stroke-linejoin="round"/><path d="M684 123h32" stroke="#26302F" stroke-width="4"/>'
             f'<rect x="630" y="276" width="16" height="10" fill="#26302F"/>'
             f'<path d="M644 178a10 10 0 0 1 10-10H752C790 168 826 226 834 270C837 288 832 298 818 298H654a10 10 0 0 1-10-10z" fill="{SPRUCE}"/>'
             f'<path d="M644 256H831.500L833.300 264H644z" fill="{OCHRE}"/>'
             f'<path d="M772 182C790 192 804 212 813 232H772z" fill="{lit}"/>'
             f'<text x="655" y="226" font-size="19" font-weight="700" fill="{CREAM}" textLength="65">ABBAS</text>'.replace("ABBAS", esc(NAME[0])))
    t.append(window(728, 182, 38, 50, driver, "d"))
    t += [wheel(x) for x in (680, 714, 770, 804)]
    t.append(f'<circle cx="825" cy="276" r="5" fill="#FFF3C4"/>')
    if night:
        t.append('<path d="M828 276L980 236V322z" fill="#FFF3C4" opacity=".28"/>')
    b.append("<defs>" + "".join(faces) + "</defs>")
    b.append('<rect y="317" width="860" height="4" fill="#59645F"/>' +
             loop("ties", "".join(f'<rect x="{x}" y="321" width="24" height="7" fill="#6B5A45"/>' for x in range(0, 860, 43))))
    b.append(f'<g class="train">{"".join(t)}</g>')

    if snow:
        b.append('<g class="fall">' + "".join(f'<circle cx="{rnd.randint(0,W+200)}" cy="{y0+dy}" r="{r}" fill="#fff" opacity=".9"/>'
                 for _ in range(75) for y0, r in ((rnd.randint(0, 350), rnd.choice((1.4, 2, 2.8))),) for dy in (0, -350)) + "</g>")
    if kind == "rain":
        b.append('<g class="fall">' + "".join(f'<path d="M{x} {y0+dy}l-5 15" stroke="#DCE9EE" stroke-width="1.5" opacity=".7"/>'
                 for x, y0 in [(rnd.randint(0, W + 200), rnd.randint(0, 350)) for _ in range(80)] for dy in (0, -350)) + "</g>")
    ink = CREAM if night else INK
    n = len(crew)
    left, big, small = (326, 28, 21) if phone else (0, 25, 17)
    head = f"{n} passenger{'s' if n != 1 else ''} on board" if n else "Be the first on board"
    b.append(f'<text x="{left+28}" y="42" font-size="{big}" font-weight="700" fill="{ink}">{head}</text>')
    if n:
        b.append(f'<text x="{left+28}" y="69" font-size="{small}" fill="{ink}">Last to board: @{esc(crew[-1]["login"])}</text>')
    if weather.get("live"):
        b.append(f'<text x="832" y="{98 if phone and n else 69 if phone else 40}" text-anchor="end" font-size="{small}" fill="{ink}">{esc(PLACE)} now: {weather["temp"]}°C</text>')
    css = "@keyframes go{to{transform:translateX(-860px)}}" + "".join(
        f".{c}{{animation:go {s}s linear infinite}}" for c, s in
        (("peaks", 150), ("clouds", 110), ("hills", 60), ("trees", 17), ("masts", 5), ("ties", 3.2)))
    css += ("@keyframes spin{to{transform:rotate(360deg)}}.spin{animation:spin .7s linear infinite}"
            "@keyframes bob{50%{transform:translateY(1.2px)}}.train{animation:bob .9s ease-in-out infinite}"
            f"@keyframes fall{{to{{transform:translate(-90px,350px)}}}}.fall{{animation:fall {7 if snow else 1.1}s linear infinite}}")
    return svg(W - left, H, f"A train crossing the Alps. {head}.", css, "".join(b), left)


# ───────────── 3. network map ─────────────
def network():
    W, H, G, B, O, Y = 860, 494, "#2F7D65", "#3F7FAE", "#E4683A", "#D99A12"
    lines = [
        (G, "M60 104H330L410 184H770", 15), (B, "M60 354H280L450 184V64H740", 18), (O, "M60 264H600L670 334H790", 16)]
    b = [f'<rect width="{W}" height="{H}" fill="#F7F1E1"/>',
         '<path d="M0 436C120 404 210 458 330 430S440 494 500 494H0z" fill="#CFE2E1"/>',
         f'<path d="M540 264V390L566 416H800" fill="none" stroke="{Y}" stroke-width="9" stroke-dasharray="13 8" stroke-linejoin="round"/>']
    for c, d, _ in lines:
        b.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="10" stroke-linejoin="round" stroke-linecap="round"/>')
    for c, d, s in lines:
        b.append(f'<g><rect x="-17" y="-7.500" width="34" height="15" rx="6" fill="{INK}"/><rect x="-11" y="-3.500" width="22" height="7" rx="2" fill="{OCHRE}"/>'
                 f'<animateMotion dur="{s}s" repeatCount="indefinite" rotate="auto" calcMode="linear" keyPoints="0;1;1;0;0" keyTimes="0;.46;.5;.96;1" path="{d}"/></g>')
    stops = [  # x, y, label, dx, dy, anchor, interchange
        (60, 104, "C/AL", 0, -20, "middle", 0), (180, 104, "NAV 2018", 0, -20, "middle", 0), (300, 104, "AL", 0, -20, "middle", 0),
        (450, 184, "Business Central", 16, -20, "start", 1), (650, 184, "EBICS", 0, 32, "middle", 0), (770, 184, "NAV→BC tracker", 0, -20, "middle", 0),
        (60, 354, "Bash", 0, 32, "middle", 0), (190, 354, "PowerShell", 0, 32, "middle", 0), (280, 354, "Atlas", 0, 32, "middle", 0),
        (560, 64, "Azure DevOps", 0, -20, "middle", 0), (740, 64, "Pipelines", 0, -20, "middle", 0),
        (60, 264, "C#", 0, -20, "middle", 0), (190, 264, "Web apps", 0, -20, "middle", 0), (370, 264, "SQL Server", 18, 32, "start", 1),
        (540, 264, "Smart Trash", 0, -22, "middle", 1), (680, 334, "Zentral Hack", 0, 32, "middle", 0), (790, 334, "BaselHack", 0, -20, "middle", 0),
        (590, 416, "Machine learning", 0, 32, "middle", 2), (704, 416, "Networks", 0, -18, "middle", 2), (795, 416, "Security", 0, 32, "middle", 2)]
    for x, y, s, dx, dy, a, big in stops:
        b.append(f'<circle cx="{x}" cy="{y}" r="{12 if big == 1 else 8.5}" fill="#fff" stroke="{Y if big == 2 else INK}" stroke-width="{5 if big == 1 else 4}"/>'
                 f'<text x="{x+dx}" y="{y+dy}" text-anchor="{a}" font-size="17" font-weight="{700 if big == 1 else 500}" fill="{INK}" '
                 f'stroke="#F7F1E1" stroke-width="5" paint-order="stroke" stroke-linejoin="round">{s}</text>')
    for i, (c, s) in enumerate(((G, "Business"), (B, "Automation"), (O, "Build"), (Y, "Under construction"))):
        x = (36, 142, 268, 350)[i]
        b.append(f'<path d="M{x} 468h22" stroke="{c}" stroke-width="8"{" stroke-dasharray=" + chr(34) + "9 4" + chr(34) if i == 3 else ""}/><text x="{x+28}" y="473.500" font-size="15" fill="{INK}">{s}</text>')
    return svg(W, H, "Rail map of skills: " + ", ".join(s[2] for s in stops), "", "".join(b))


def network_phone():
    """The same map, top to bottom, so the labels stay readable on a phone."""
    W, H, G, B, O, Y = 480, 810, "#2F7D65", "#3F7FAE", "#E4683A", "#D99A12"
    lines = [(G, "M165 60V580", 14), (B, "M455 60V140L40 555V695", 18), (O, "M330 60V300L355 325V535", 15)]
    b = [f'<rect width="{W}" height="{H}" fill="#F7F1E1"/>',
         '<path d="M0 742C90 716 150 758 260 738S400 744 480 728V810H0z" fill="#CFE2E1"/>',
         f'<path d="M355 395H425L445 415V715" fill="none" stroke="{Y}" stroke-width="9" stroke-dasharray="13 8" stroke-linejoin="round"/>']
    for c, d, _ in lines:
        b.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="10" stroke-linejoin="round" stroke-linecap="round"/>')
    for c, d, s in lines:
        b.append(f'<g><rect x="-17" y="-7.500" width="34" height="15" rx="6" fill="{INK}"/><rect x="-11" y="-3.500" width="22" height="7" rx="2" fill="{OCHRE}"/>'
                 f'<animateMotion dur="{s}s" repeatCount="indefinite" rotate="auto" calcMode="linear" keyPoints="0;1;1;0;0" keyTimes="0;.46;.5;.96;1" path="{d}"/></g>')
    stops = [  # x, y, label, side, 1 = interchange, 2 = under construction
        (165, 60, "C/AL", -1, 0), (165, 120, "NAV 2018", -1, 0), (165, 180, "AL", -1, 0),
        (165, 430, "Business Central", 1, 1), (165, 500, "EBICS", 1, 0), (165, 580, "NAV→BC tracker", 1, 0),
        (455, 60, "Bash", -1, 0), (455, 115, "PowerShell", -1, 0), (393, 202, "Atlas", 1, 0), (40, 635, "Azure DevOps", 1, 0), (40, 695, "Pipelines", 1, 0),
        (330, 60, "C#", -1, 0), (330, 120, "Web apps", -1, 0), (330, 265, "SQL Server", 1, 1),
        (355, 395, "Smart Trash", -1, 1), (355, 480, "Zentral Hack", -1, 0), (355, 535, "BaselHack", -1, 0),
        (445, 615, "Machine learning", -1, 2), (445, 665, "Networks", -1, 2), (445, 715, "Security", -1, 2)]
    for x, y, s, side, big in stops:
        dy = 18 if big == 1 and side == 1 else 6
        b.append(f'<circle cx="{x}" cy="{y}" r="{12 if big == 1 else 8.5}" fill="#fff" stroke="{Y if big == 2 else INK}" stroke-width="{5 if big == 1 else 4}"/>'
                 f'<text x="{x+side*20}" y="{y+dy}" text-anchor="{"start" if side == 1 else "end"}" font-size="17" font-weight="{700 if big == 1 else 500}" fill="{INK}" '
                 f'stroke="#F7F1E1" stroke-width="5" paint-order="stroke" stroke-linejoin="round">{s}</text>')
    for i, (c, s) in enumerate(((G, "Business"), (B, "Automation"), (O, "Build"), (Y, "Under construction"))):
        x, y, dash = 36 + i % 2 * 200, 768 + i // 2 * 25, ' stroke-dasharray="9 4"' if i == 3 else ""
        b.append(f'<path d="M{x} {y}h22" stroke="{c}" stroke-width="8"{dash}/><text x="{x+30}" y="{y+5.5}" font-size="16" fill="{INK}">{s}</text>')
    return svg(W, H, "Rail map of skills: " + ", ".join(s[2] for s in stops), "", "".join(b))


# ───────────── 4. ticket (the button) ─────────────
def ticket():
    W, H = 460, 116
    b = (f'<path d="M14 0H332a12 12 0 0 0 24 0H446a14 14 0 0 1 14 14V102a14 14 0 0 1-14 14H356a12 12 0 0 0-24 0H14A14 14 0 0 1 0 102V14A14 14 0 0 1 14 0z" fill="{OCHRE}"/>'
         f'<path d="M344 20V98" stroke="{INK}" stroke-width="2.500" stroke-dasharray="2 7" stroke-linecap="round"/>'
         f'<text x="26" y="54" font-size="31" font-weight="700" fill="{INK}">Board my train</text>'
         f'<text x="26" y="84" font-size="17" fill="{INK}">Free ticket. One more click.</text>'
         f'<g class="nudge"><path d="M378 58h46M406 38l20 20-20 20" fill="none" stroke="{INK}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/></g>')
    return svg(W, H, "Board my train", "@keyframes n{50%{transform:translateX(6px)}}.nudge{animation:n 1.6s ease-in-out infinite}", b)


# ───────────── live data ─────────────
def http(url, method="GET", data=None, raw=False):
    req = urllib.request.Request(url, method=method, data=json.dumps(data).encode() if data else None,
                                 headers={"User-Agent": "station-profile", "Accept": "*/*"})
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    tries = 3 if method == "GET" else 1      # never repeat a comment
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                body = r.read()
                return (body, r.headers.get_content_type()) if raw else json.loads(body)
        except OSError as e:
            if n == tries - 1 or 400 <= getattr(e, "code", 500) < 500:
                raise
            time.sleep(2 ** n)


def read_weather(cur):
    code = int(cur["weather_code"])
    kind = ("clear" if code <= 1 else "cloud" if code <= 3 else "fog" if code in (45, 48) else
            "snow" if code in (71, 73, 75, 77, 85, 86) else "rain")
    return {"kind": kind, "day": bool(cur["is_day"]), "temp": round(cur["temperature_2m"]), "live": True}


def get_weather():
    try:
        return read_weather(http(f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
                                 "&current=temperature_2m,weather_code,is_day")["current"])
    except Exception as e:
        print("weather unavailable:", e)
        return {"kind": "clear", "day": True}


def avatar(login):
    try:
        data, kind = http(f"https://github.com/{login}.png?size=64", raw=True)
        if kind in ("image/png", "image/jpeg") and len(data) < 60_000:
            return f"data:{kind};base64,{base64.b64encode(data).decode()}"
    except Exception as e:
        print("no avatar for", login, e)


def pick_crew(issues):
    """Oldest first, one seat per person. Only the login is ever used, never text a visitor typed."""
    crew, seen = [], set()
    for i in issues:
        login = (i.get("user") or {}).get("login", "")
        if (not is_ticket(i)
                or BLOCK_LABEL in [l["name"] for l in i["labels"]]
                or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", login) or login.lower() in seen):
            continue
        seen.add(login.lower())
        crew.append({"login": login})
    return crew


def get_issues(repo):
    out, page = [], 1
    while True:
        part = http(f"https://api.github.com/repos/{repo}/issues?state=all&sort=created&direction=asc&per_page=100&page={page}")
        out += part
        if len(part) < 100:
            return out
        page += 1


def write(name, text):
    (OUT / name).write_text(text, encoding="utf-8")


def is_ticket(issue):
    return "pull_request" not in issue and issue["title"].strip().lower().startswith(TICKET_TITLE.lower())


def welcome(repo, issues):
    owner = repo.split("/")[0]
    for i in issues:
        if i["state"] == "open" and is_ticket(i):
            api = f"https://api.github.com/repos/{repo}/issues/{i['number']}"
            try:  # close first: if the comment then fails, nobody is greeted twice
                http(api, "PATCH", {"state": "closed"})
                http(api + "/comments", "POST", {"body": f"Ticket checked, welcome on board! Your seat shows up on [the profile](https://github.com/{owner}) in a few minutes."})
            except Exception as e:
                print("could not check ticket", i["number"], e)


def main():
    OUT.mkdir(exist_ok=True)
    write("board.svg", board())
    write("network.svg", network())
    write("network-phone.svg", network_phone())
    write("ticket.svg", ticket())

    repo = os.environ.get("GITHUB_REPOSITORY", "")
    try:
        issues = get_issues(repo) if repo else []
    except Exception as e:
        print("passenger list unavailable:", e)
        if (OUT / "train.svg").exists() and (OUT / "train-phone.svg").exists():
            return  # keep the last train rather than show an empty one
        issues = []
    crew = pick_crew(issues)
    for p in crew[-SEATS:]:
        p["avatar"] = avatar(p["login"])
    owner = repo.split("/")[0]
    driver = {"login": owner, "avatar": avatar(owner)} if owner else {"login": NAME[0]}
    weather = get_weather()
    write("train.svg", scene(weather, crew, driver))
    write("train-phone.svg", scene(weather, crew, driver, phone=True))
    welcome(repo, issues)


if __name__ == "__main__":
    main()
