#!/usr/bin/env python3
"""Build https://book.ozarland.com/ from the Markdown of the book.

    python3 tools/site/build.py [--out build/site]

The text of the book is not changed. Each page of chapters/ and appendices/ is converted to HTML with
pandoc, exactly as written. site/contents.json gives the order, the parts and one sentence per page,
used on the home page and as the description of the page. Only the navigation is adapted to the site:
the "Part" label at the top of a chapter and the Previous / Contents / Next line at the bottom are
written by this script, and links between chapters open the corresponding page of the site.

Requires pandoc. Fails (exit 1) when a page of the book is missing from site/contents.json, an entry has
no page, or a link or image of the generated site does not resolve.
"""
import argparse
import html
import json
import posixpath
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "https://github.com/OzarLand/openstack-the-day-after-tomorrow"
SITE = "https://book.ozarland.com/"
BOOK = "OpenStack, the Day After Tomorrow"
SUBTITLE = "Operating Mission-Critical OpenStack Platforms"

# The path of OzarLand. The book is one of the subjects of its last stage. The bar and site/assets/bar.css are the
# same on the five sites; the original is site/assets/bar.css of OzarLand/ozarland.
STAGES = ("Understand", "Use", "Deploy", "Operate", "Repair", "Advanced")

BOX_CLASSES = {"Technical note": "box-tech", "Principle": "box-principle", "From the field": "box-field"}

def page_url(md_path):
    """chapters/01-x.md -> chapters/01-x/ (the site mirrors the repository paths)."""
    return md_path[: -len(".md")] + "/"


def rel(from_url, to_url):
    """Relative address from the page at from_url (a directory URL, '' for the home page) to to_url."""
    depth = from_url.count("/") if from_url else 0
    prefix = "../" * depth
    return (prefix + to_url) or "./"


def strip_navigation(md):
    """Remove the part label above a chapter title and the Previous / Contents / Next line at the end."""
    lines = md.rstrip("\n").split("\n")
    if lines and re.fullmatch(r"\*(Part [IVX]+ — .+|Appendices)\*", lines[0].strip()):
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip() == "---":
            tail = "\n".join(lines[i + 1:])
            if "Contents](../README.md)" in tail:
                lines = lines[:i]
            break
    return "\n".join(lines).rstrip() + "\n"


def pandoc(md):
    out = subprocess.run(
        ["pandoc", "--from=markdown-implicit_figures", "--to=html5", "--wrap=none"],
        input=md, capture_output=True, text=True, check=True)
    return out.stdout


def rewrite_links(body, src, url, known):
    """Point links between pages at the site, images at the copied figures, other repository files at GitHub."""
    src_dir = posixpath.dirname(src)

    def fix(match):
        attr, target = match.group(1), html.unescape(match.group(2))
        if re.match(r"^[a-z]+:|^#|^//", target):
            return match.group(0)
        path, _, frag = target.partition("#")
        resolved = posixpath.normpath(posixpath.join(src_dir, path))
        if resolved == "README.md":
            new = rel(url, "") + (f"#{frag}" if frag else "#contents")
        elif resolved in known:
            new = rel(url, page_url(resolved)) + (f"#{frag}" if frag else "")
        elif resolved.startswith("assets/"):
            new = rel(url, resolved)
        else:
            new = f"{REPO}/blob/main/{resolved}" + (f"#{frag}" if frag else "")
        return f'{attr}="{html.escape(new)}"'

    return re.sub(r'\b(href|src)="([^"]*)"', fix, body)


def style_boxes(body):
    """Give the three kinds of boxed passage their look; their text is left as written."""
    def fix(match):
        kind = match.group(1)
        cls = BOX_CLASSES[kind]
        return f'<blockquote class="box {cls}">\n<p><strong>{kind}'
    return re.sub(r"<blockquote>\s*<p><strong>(Technical note|Principle|From the field)", fix, body)


def figures(body):
    """Figures keep their caption; they get a light plate so that the drawings read on a dark page too."""
    return re.sub(r'<p><img ([^>]*)></p>', r'<p class="figure"><img \1 loading="lazy"></p>', body)


def visible_text(fragment):
    """The words a reader sees, without markup: used to prove that framing the text did not change it."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def removed_lines_are_navigation(md):
    """Only the part label and the Previous / Contents / Next line may be left out of a page."""
    kept = strip_navigation(md).split("\n")
    removed = [line for line in md.split("\n") if line.strip() and line not in kept]
    return all(re.fullmatch(r"\*(Part [IVX]+ — .+|Appendices)\*|---|\[.*\]\(.*\.md\).*", line.strip()) for line in removed)


def page_title(page):
    title = re.search(r"^# (.+)$", (ROOT / page["file"]).read_text(encoding="utf-8"), re.M)
    return title.group(1).strip() if title else BOOK


def short_title(page):
    """The title without its "Chapter 4 — " or "Appendix A — "."""
    return page.get("title") or re.sub(r"^(Chapter|Appendix) \w+ — ", "", page_title(page))


def head(title, description, url, extra="", home=False):
    asset = rel(url, "assets/")
    social = SITE + "assets/img/social.jpg"
    return f"""<!doctype html>
<html lang="en"{' class="home"' if home else ''}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{SITE}{url}">
<link rel="icon" href="{asset}favicon.svg" type="image/svg+xml">
<link rel="preload" href="{asset}fonts/archivo.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{asset}book.css">
<link rel="stylesheet" href="{asset}bar.css">
<meta property="og:site_name" content="OzarLand">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{SITE}{url}">
<meta property="og:image" content="{social}">
<meta name="twitter:card" content="summary_large_image">
{extra}</head>
"""


def bar(url):
    links = "".join(
        f'<a href="https://ozarland.com/{name.lower()}/"' + (' aria-current="true">' if name == STAGES[-1] else ">") +
        f"<span>{number}</span>{name}</a>"
        for number, name in enumerate(STAGES, 1)
    )
    return f"""<header class="ozb">
<div class="ozb__row">
<a class="ozb__brand" href="https://ozarland.com/"><img src="{rel(url, 'assets/ozarland-logo.svg')}" alt="OzarLand" width="154" height="44"></a>
<nav class="ozb__stages" aria-label="Stages of the path">{links}</nav>
<div class="ozb__side"><a class="ozb__ask" href="https://ozarland.com/questions/">Questions</a><a href="https://ozarland.com/search/">Search</a><a class="ozb__incident" href="https://ozarland.com/incident/">Incident</a></div>
</div>
<details class="ozb__pick"><summary>Stage {len(STAGES)} of {len(STAGES)}: {STAGES[-1]}</summary><nav aria-label="All the stages">{links}<a class="ozb__more" href="https://ozarland.com/questions/">Questions and discussions</a></nav></details>
</header>
"""


def topbar(url):
    return f"""<a class="skip" href="#main">Skip to the content</a>
{bar(url)}<header class="top">
  <div class="wrap">
    <a class="brand" href="{rel(url, '')}">{BOOK}</a>
    <nav aria-label="Main">
      <a href="{rel(url, '')}#contents">Contents</a>
      <a href="{REPO}">GitHub</a>
    </nav>
  </div>
</header>
"""


def footer(url):
    return f"""<footer>
  <div class="wrap">
    <p>The text of the book is published as written, from
    <a href="{REPO}">OzarLand/openstack-the-day-after-tomorrow</a>. An independent, personal contribution to the OpenStack
    community, not a publication of the OpenInfra Foundation, of a publisher, or of any employer or client. Part of
    <a href="https://ozarland.com/">OzarLand</a>.</p>
    <p>Copyright © 2026 Soufian Zaouam. Released under the
    <a href="https://www.apache.org/licenses/LICENSE-2.0">Apache License, Version 2.0</a>.
    <a href="{REPO}/issues/new?template=errata.yml">Report an error</a> ·
    <a href="{REPO}/blob/main/CHANGELOG.md">Changelog</a></p>
  </div>
</footer>
</body>
</html>
"""


def build_page(contents, page, index, pages, known, out_dir):
    src = page["file"]
    url = page_url(src)
    md = (ROOT / src).read_text(encoding="utf-8")
    if not removed_lines_are_navigation(md):
        raise SystemExit(f"{src}: leaving out the navigation would remove text of the book")
    original = pandoc(strip_navigation(md))
    body = figures(style_boxes(rewrite_links(original, src, url, known)))
    if visible_text(body) != visible_text(original):
        raise SystemExit(f"{src}: the published text differs from the book")
    prev_page = pages[index - 1] if index > 0 else None
    next_page = pages[index + 1] if index + 1 < len(pages) else None

    where = html.escape(contents["parts"][page["part"]])
    if page.get("chapter"):
        where += f' <span>Chapter {page["chapter"]} of 20</span>'
    links = []
    for rel_name, label, other in (("prev", "Previous", prev_page), ("next", "Next", next_page)):
        if other:
            links.append(f'<a rel="{rel_name}" href="{rel(url, page_url(other["file"]))}"><span>{label}</span>'
                         f'{html.escape(short_title(other))}</a>')
    doc = head(f"{page_title(page)} · {BOOK}", page["summary"], url)
    doc += "<body>\n" + topbar(url)
    doc += (f'<main id="main" class="reading">\n<p class="where"><a href="{rel(url, "")}#contents">Contents</a> {where}</p>\n'
            f'<article class="book-text">\n{body}</article>\n'
            f'<nav class="turn" aria-label="Previous and next page">{"".join(links)}</nav>\n</main>\n') + footer(url)
    target = out_dir / url / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf-8")


def control_spectrum():
    """The six levels of control, in the words of Chapter 5."""
    text = (ROOT / "chapters/05-assessing-platform-control.md").read_text(encoding="utf-8")
    levels = re.findall(r"^- \*\*(Unknown|Visible|Understood|Controlled|Recoverable|Sustainable)\.\*\* (.+)$", text, re.M)
    if len(levels) != 6:
        raise SystemExit("chapters/05-assessing-platform-control.md: the six levels of control were not found")
    return "".join(f"<li><strong>{name}</strong>{html.escape(meaning)}</li>" for name, meaning in levels)


def build_home(contents, pages, out_dir):
    parts = []
    for key, label in contents["parts"].items():
        rows = []
        for page in pages:
            if page["part"] != key:
                continue
            number = f'<span class="num">{page["chapter"]}</span>' if page.get("chapter") else '<span class="num"></span>'
            rows.append(f'<li>{number}<a href="{page_url(page["file"])}">{html.escape(short_title(page))}</a>'
                        f'<p>{html.escape(page["summary"])}</p></li>')
        parts.append(f'<section class="part"><h3>{html.escape(label)}</h3><ol>{"".join(rows)}</ol></section>')
    first = page_url("chapters/00-introduction.md")
    chapters = sum(1 for page in pages if page.get("chapter"))

    doc = head(f"{BOOK} · {SUBTITLE}",
               "A free book on operating OpenStack in production for years: control, recovery, upgrades, teams and decisions, in twenty chapters.",
               "", '<meta property="og:type" content="book">\n<meta name="theme-color" content="#04101e">\n', home=True)
    doc += "<body>\n" + topbar("")
    doc += f"""<main id="main">
<section class="hero" aria-labelledby="title">
  <picture>
    <source media="(max-width: 46rem)" srcset="assets/img/aisle-narrow.webp" width="740" height="900">
    <img src="assets/img/aisle.webp" width="1600" height="900" fetchpriority="high" alt="A dark data centre aisle between two rows of racks, their blue cables lit by thin lines of light.">
  </picture>
  <div class="wrap">
    <h1 id="title">{BOOK}</h1>
    <p class="subtitle">{SUBTITLE}, by Soufian Zaouam</p>
    <p>Most OpenStack material stops where the real work begins: the platform is deployed, the services answer. This
    book is about the years that follow, when it has to stay stable, observable, upgradable, secure and understandable
    by the people who operate it.</p>
    <p class="actions">
      <a class="cta primary" href="{first}">Start reading</a>
      <a class="cta" href="#contents">See the contents</a>
    </p>
  </div>
</section>

<section class="band" aria-labelledby="contents">
  <div class="wrap">
    <h2 id="contents">Contents</h2>
    <p class="intro">{chapters} chapters in six parts, then the appendices. Free to read, share and adapt.</p>
    {''.join(parts)}
  </div>
</section>

<section class="band levels" aria-labelledby="levels">
  <div class="wrap">
    <h2 id="levels">Do you still control your platform?</h2>
    <p class="intro">The book places each capability of a platform on six levels. These are the criteria of
    <a href="{page_url("chapters/05-assessing-platform-control.md")}">Chapter 5</a>.</p>
    <ol>{control_spectrum()}</ol>
  </div>
</section>

<section class="band" aria-labelledby="about">
  <div class="wrap about">
    <h2 id="about">About the book</h2>
    <div>
    <p>Its central thesis is that operating OpenStack in production is not only a technical problem. It is
    also a problem of visibility, stability, organisation, governance and risk management. It draws on more than five
    years of running OpenStack platforms in production; real experience has been generalised into patterns and
    principles, and no client, employer, project or environment is described or identifiable. It assumes a working
    knowledge of OpenStack. It is not an installation guide and does not replace the official documentation.</p>
    <p>Every chapter is published as written. The same text can be read as plain Markdown
    <a href="{REPO}#read-the-book-on-github">on GitHub</a>.</p>
    <h3>Citing this book</h3>
    <p class="cite">Zaouam, S. (2026). <em>{BOOK}: {SUBTITLE}</em>. {SITE}</p>
    <p>Give the date on which you read it. A machine-readable citation is in
    <a href="{REPO}/blob/main/CITATION.cff">CITATION.cff</a>.</p>
    </div>
  </div>
</section>
</main>
"""
    doc += footer("")
    (out_dir / "index.html").write_text(doc, encoding="utf-8")


def write_engine_files(contents, pages, out_dir):
    """What search engines and assistants read: robots.txt, sitemap.xml and llms.txt."""
    (out_dir / "robots.txt").write_text(
        "# The book is open content (Apache-2.0): search engines, AI search and answer\n"
        "# engines, and AI training crawlers are all welcome.\n\n"
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\n", encoding="utf-8")

    urls = [""] + [page_url(page["file"]) for page in pages]
    (out_dir / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{SITE}{url}</loc></url>\n" for url in urls) + "</urlset>\n", encoding="utf-8")

    raw = REPO.replace("https://github.com/", "https://raw.githubusercontent.com/") + "/main/"
    lines = [
        f"# {BOOK}", "",
        f"> {SUBTITLE}, by Soufian Zaouam. A free, Apache-2.0 book about the years after an OpenStack platform is",
        "> deployed: keeping it stable, observable, upgradable, secure and understandable by the people who operate it.", "",
        "Each page holds a chapter as written. The Markdown link gives the text of the chapter alone.",
        "It is a part of OzarLand: https://ozarland.com/llms.txt",
    ]
    section = None
    for page in pages:
        if page["part"] != section:
            section = page["part"]
            lines += ["", f"## {contents['parts'][section]}", ""]
        lines.append(f"- [{page_title(page)}]({SITE}{page_url(page['file'])}) ([Markdown]({raw}{page['file']})): {page['summary']}")
    (out_dir / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def check_links(out_dir):
    errors = []
    for page in out_dir.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        for target in re.findall(r'\b(?:href|src)="([^"]+)"', text):
            target = html.unescape(target)
            if re.match(r"^[a-z]+:|^#|^//", target):
                continue
            if page.name == "404.html" and target.startswith("/"):
                continue
            path = target.split("#")[0]
            resolved = (page.parent / path).resolve() if path else page
            if resolved.is_dir():
                resolved = resolved / "index.html"
            if not resolved.exists():
                errors.append(f"{page.relative_to(out_dir)}: {target} does not resolve")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default="build/site")
    args = parser.parse_args()
    out_dir = (ROOT / args.out).resolve()

    contents = json.loads((ROOT / "site/contents.json").read_text(encoding="utf-8"))
    pages = contents["pages"]
    known = {p["file"] for p in pages}
    on_disk = {str(p.relative_to(ROOT)) for d in ("chapters", "appendices") for p in (ROOT / d).glob("*.md")}
    problems = [f"{f}: page of the book missing from site/contents.json" for f in sorted(on_disk - known)]
    problems += [f"{f}: entry of site/contents.json with no page" for f in sorted(known - on_disk)]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(ROOT / "site", out_dir, ignore=shutil.ignore_patterns("index.html", "contents.json"))
    shutil.copytree(ROOT / "assets/figures", out_dir / "assets/figures")
    for index, page in enumerate(pages):
        build_page(contents, page, index, pages, known, out_dir)
    build_home(contents, pages, out_dir)
    write_engine_files(contents, pages, out_dir)

    errors = check_links(out_dir)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"{len(pages)} pages of the book, and the home page written to {out_dir.relative_to(ROOT)}: all links resolve.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
