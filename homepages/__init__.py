"""Archived homepage designs. Reuse the original frozen page around each new hero."""
from html import escape
from pathlib import Path

from aiohttp import web

BASE = Path(__file__).parent
DESIGNS = {
    "v1": ("Original Galaxy", "The first homepage opens with a simulated galaxy."),
    "v2": ("See your brainwaves", "Compare a simulated alpha signal with your resting level."),
    "v3": ("Two players, one sky", "Switch on two simulated signals to light the Big Dipper."),
    "v4": ("Grow a tree", "Preview how time in a chosen EEG range adds up across sessions."),
    "v5": ("Can you light a star together?", "Explore the first Ideaflow project page through a two-player simulation."),
    "v6": ("What if meditation gave you feedback?", "Explore the purpose of Mind Gym through solo and shared practice."),
    "v7": ("You sit still. Your mind has plans.", "Two breaths in, you’re halfway through an email. Coming back is one rep."),
    "v8": ("Mind Gym", "Listen to changes in your brain’s electrical activity as you meditate."),
    "v9": ("Standalone Mind Gym", "Open a running local app or download the source from the project page."),
}


def archived(request):
    version = request.match_info.get("version", "v1")
    if version not in DESIGNS:
        raise web.HTTPNotFound()
    return version


async def image(request):
    return web.FileResponse(BASE / archived(request) / "preview.png")


async def gallery(request):
    version = archived(request)
    listing = request.path == "/homepages"
    title, description = DESIGNS[version]
    html = (BASE / "v1/home.html").read_text(encoding="utf-8")
    if listing:
        title = "Homepage versions"
        description = "Explore the original Mind Gym homepage and the designs that followed."
        cards = "".join(
            f'<a href="/homepages/{v}"><img loading="lazy" width="1200" height="630" '
            f'src="/homepages/{v}/preview.png" alt=""><span class="num">{v} · '
            f'{"Original" if v == "v1" else "Proposal"}</span><h3>{escape(name)} ↗</h3>'
            f'<p>{escape(detail)}</p></a>' for v, (name, detail) in sorted(DESIGNS.items()))
        html = html[:html.index('<main id="home">')] + f"""
        <main><div class="intro"><div class="eyebrow">Mind Gym / Design archive</div>
        <h1>Homepage <em>versions</em></h1>
        <p>Open a version to try it. The first design remains the homepage.</p></div>
        <div class="compare">{cards}</div></main></div></body></html>"""
        css = """.compare{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(390px,100%),1fr));gap:46px 30px;padding-bottom:64px}
        .compare img{width:100%;height:auto;border:1px solid #ffffff30;border-radius:16px;margin-bottom:14px}
        .compare a:hover img{border-color:var(--gold)}.compare .num{margin-bottom:7px}.intro{padding:42px 0}"""
        html = html.replace("</style>", css + "</style>")
    else:
        content = BASE / version / "content.html"
        if content.exists():
            # Full project pages have their own body and artwork, without the game directory.
            html = html[:html.index('<main id="home">')] + '<main>' + content.read_text(encoding="utf-8") + '</main></div></body></html>'
        else:
            if version != "v1":
                hero = (BASE / version / "hero.html").read_text(encoding="utf-8")
                html = html[:html.index('<div class="hero">')] + hero + html[html.index('<section id="sessions">'):]
            script = (BASE / "v1/home.js").read_text(encoding="utf-8")
            if 'id="cosmos"' not in html:
                script = script[:script.index("  const particles=")] + script[script.index("  function draw("):]
            html = html.replace('<script src="/home.js"></script>', f"<script>{script}</script>")
        html = html.replace('href="/#', 'href="#')
        html = html.replace('</style>', 'nav[aria-label="Homepage versions"]{flex-wrap:wrap;gap:10px 16px}</style>', 1)
        switcher = '<a href="/homepages">All versions</a>' + "".join(
            f'<a href="/homepages/{v}"' + (' aria-current="page"' if v == version else '') +
            f' title="{escape(name)}">{v.upper()}</a>' for v, (name, _) in sorted(DESIGNS.items()))
        before, _, after = html.partition('<nav aria-label="Main">')
        html = before + '<nav aria-label="Homepage versions">' + switcher + '</nav>' + after.partition('</nav>')[2]
    values = {"view": "home", "title": title + " — Mind Gym", "description": description,
              "image": str(request.url.with_path(f"/homepages/{version}/preview.png"))}
    for key, value in values.items():
        html = html.replace("{{" + key + "}}", escape(value))
    return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-store"})


def routes():
    return [web.get("/homepages", gallery), web.get("/homepages/{version}", gallery),
            web.get("/homepages/{version}/preview.png", image)]
