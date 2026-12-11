"""The frame of every page: head, masthead, footer; and the pages that are only a frame."""

import json

from . import theme
from .text import day, esc, ext

NAV_SCRIPT = """<script>
(function () {
  var current = document.querySelector('.nav [aria-current]');
  if (current) current.scrollIntoView({block: 'nearest', inline: 'center'});
  var views = document.querySelector('.subnav-in');
  if (views) views.addEventListener('focusin', function (event) {
    if (views.scrollWidth > views.clientWidth) {
      event.target.scrollIntoView({block: 'nearest', inline: 'nearest'});
    }
  });
})();
</script>"""


def build_views(site):
    """The build's second navigation row and the section each result belongs to."""
    config = site.config.get("build_navigation")
    if not config or site.walk_page not in dict(site.config["nav"]):
        return {}, {}
    views = {site.walk_page: "Overview"}
    sections = {site.walk_page: site.walk_page}
    run = site.last_run or {}
    if run.get("state") == "read":
        from .lastrun import TAG_IDS

        for prefix, record in (("", run), (TAG_IDS, run.get("of_tag") or {})):
            if not any(record.get(key) for key in ("before_after", "diagnostics", "review")):
                continue
            page = prefix + "before-after.html"
            views[page] = config["comparison"] if not prefix else "Tagged build comparison"
            sections[page] = page
            for pair in record.get("pairs") or {}:
                sections[prefix + pair] = page
    documents = {doc["page"] for doc in site.docs}
    for page, label in config.get("pages", {}).items():
        if page in documents:
            views[page] = label
            sections[page] = page
    order = [site.walk_page, *config.get("order", []), *views]
    return {page: views[page] for page in order if page in views}, sections

# The accounts of Départ de Sentier, each with a visible label: whose it is.
SOCIAL = (
    '<ul class="footer-social"><li><a href="https://github.com/sentier-dev" title="Départ de Sentier’s Sentier projects on GitHub"><svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg><span>sentier-dev on GitHub</span></a></li>'
    '<li><a href="https://www.linkedin.com/company/d%C3%A9part-de-sentier/" title="Départ de Sentier on LinkedIn"><svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 0 1-2.063-2.065 2.064 2.064 0 1 1 2.063 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/></svg><span>LinkedIn</span></a></li></ul>'
)


def shell(site, title, body, current, up="", page=None, description=None, head=""):
    """One page. `current` is the navigation item to mark, `page` the address of this page
    from the site root (for the canonical link), `up` the way back to the root."""
    c = site.config
    home = page == "index.html"
    full = c["home_title"] if home else f'{title} · {c["title_suffix"]}'
    described = description or c["description"]
    owner = c.get("nav_parents", {}).get(current, current)
    views = c.get("section_navigation", {}).get(owner, {})
    section = current if current in views else owner
    build_section = site.build_sections.get(page) if not home else None
    if build_section or (home and site.build_views and c["build_navigation"].get("on_home")):
        views, section = site.build_views, build_section
        nav_parent = site.walk_page
        if build_section:
            owner = site.walk_page
    else:
        nav_parent = owner
    subnav = ""
    if views:
        links = "".join(
            f'<a href="{up}{esc(href)}"'
            + (' aria-current="page"' if section and href == page else ' aria-current="location"' if href == section else "")
            + f'>{esc(label)}</a>' for href, label in views.items()
        )
        parent = dict(c["nav"])[nav_parent]
        subnav = f'<nav class="subnav" aria-label="{esc(parent)}: its parts"><div class="wrap subnav-in">{links}</div></nav>'
    nav = "".join(
        f'<a href="{up}{href}"' + (' aria-current="page"' if href == owner else "") + f">{esc(label)}</a>"
        for href, label in c["nav"]
    )
    footer = "".join(f'<a href="{up}{href}">{esc(label)}</a>' for href, label in c["footer"])
    footer += f'<a href="{esc(site.repo)}">Repository</a><a href="{esc(site.repo)}/issues/new/choose">Open an issue</a>'
    if c.get("sibling_url"):
        footer += f'<a href="{esc(c["sibling_url"])}">{esc(c["sibling_name"])}</a>'
    notice = (
        '<aside class="preview-notice" aria-label="Preview"><div class="wrap"><strong>Preview.</strong> '
        "This is a proposed version of the site, not the published one. "
        f'{ext(site.preview_url, "See the pull request")}</div></aside>'
        if site.preview_url else ""
    )
    if not notice and getattr(site, "elsewhere", False):
        # A copy that another repository builds (a fork) is not the site of this workspace.
        notice = (
            '<aside class="preview-notice" aria-label="Preview"><div class="wrap"><strong>Preview.</strong> '
            f"This copy of the site is built from <code>{esc(site.built_by)}</code>. It is not the published site. "
            f'{ext("https://github.com/" + site.built_by, "See where it is built")}</div></aside>'
        )
    built = f"Built on {day(site.built, long=True)}" + (f" from revision {esc(site.revision)}" if site.revision else "")
    built += "; comment counts as read from GitHub at that time." if site.issues_source else "."
    p = esc(site.provider)
    canonical = f'<link rel="canonical" href="{esc(c["site_url"] + page)}"><meta property="og:url" content="{esc(c["site_url"] + page)}">' if page else ""
    # A site with an index colour of its own says so on every page: the stylesheet is the same
    # file on every dataset site, and this one rule sets its tokens.
    colours = getattr(site, "theme", None)
    marked = ' class="has-index"' if colours else ""
    tokens = f"<style>{theme.rule(colours)}</style>" if colours else ""
    tint = colours["index"] if colours else "#3c5343"
    return f'''<!doctype html>
<html lang="en"{marked}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(full)}</title><meta name="description" content="{esc(described)}"><meta name="theme-color" content="{tint}">{canonical}<meta property="og:title" content="{esc(title if not home else full)}"><meta property="og:description" content="{esc(described)}"><meta property="og:type" content="website"><link rel="icon" href="{up}assets/favicon-32x32.png" type="image/png"><link rel="preload" href="{up}assets/nunito-latin.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="{up}style.css">{tokens}<link rel="alternate" type="application/atom+xml" title="Changes to the findings" href="{up}feed.xml">{head}</head><body>
<a class="skip" href="#main">Skip to content</a>
<header class="masthead"><div class="wrap masthead-in"><a class="logo" href="https://www.d-d-s.ch/"><img src="{up}assets/dds-logo.svg" alt="Départ de Sentier" width="120" height="56"></a><a class="site-name" href="{up}index.html"><strong>{esc(site.dataset)}</strong><span>Community workspace</span></a><nav class="nav" aria-label="Main navigation">{nav}</nav>{ext(site.repo, "GitHub", "repo ext")}</div></header>
{subnav}{notice}<main id="main">{body}</main>
<footer class="footer"><div class="wrap footer-in"><div class="footer-top"><div class="footer-brand"><strong>{esc(site.dataset)} community workspace</strong><span>A Sentier project by <a href="https://www.d-d-s.ch/projects.html">Départ de Sentier</a></span></div>{SOCIAL}</div><nav class="footer-links" aria-label="Footer">{footer}</nav><div class="footer-fine"><p>This site is not run by {p}, and nothing on it implies {p}'s endorsement. {p} publishes the {esc(site.dataset)} inventory database under its own Terms of Use.</p><p>Départ de Sentier, Dorfsteig 8, 5223 Riniken AG, Switzerland <span class="sep">·</span> <a href="https://www.zefix.ch/en/search/entity/list/firm/1550430">UID CHE-329.638.515</a> <span class="sep">·</span> <a href="https://github.com/Depart-de-Sentier/dds-logo">Logo</a> by Sylvain Prevost</p><p>{built}</p></div></div></footer>
{NAV_SCRIPT}
</body></html>
'''


def contents(sections, beside=""):
    """"On this page", beside a prose page with three or more sections; and what else the
    page puts beside its text."""
    if len(sections) < 3 and not beside:
        return ""
    listed = (
        '<div class="toc-list"><p class="card-label">On this page</p><ul>'
        + "".join(f'<li><a href="#{esc(anchor)}">{name}</a></li>' for anchor, name in sections)
        + "</ul></div>"
    ) if len(sections) >= 3 else ""
    return f'<aside class="rail toc" aria-label="On this page">{listed}{beside}</aside>'


def prose_page(site, doc, body, sections, listing=False, up="", opening="", beside=""):
    """A Markdown page. A page that holds a list of records takes the full width; any other
    keeps the reading width and gets its contents beside it. `opening` is what stands above
    both, over the full width: the page's title and the block that opens it."""
    top = f'<div class="wrap page-opening"><div class="prose wide">{opening}</div></div>' if opening else ""
    after = " after-opening" if opening else ""
    if listing:
        inner = f'{top}<div class="wrap page{after}"><article class="prose wide">{body}</article></div>'
    else:
        inner = f'{top}<div class="wrap page with-rail{after}"><article class="prose">{body}</article>{contents(sections, beside)}</div>'
    return shell(site, doc["title"], inner, doc.get("nav", doc["page"]), up=up, page=doc["page"],
                 description=doc.get("description"))


def generated_page(site, title, body, page, current=None, up="", description=None, head=""):
    """A page the build writes without a Markdown source: full width, same frame."""
    inner = f'<div class="wrap page"><article class="prose wide">{body}</article></div>'
    return shell(site, title, inner, current or page, up=up, page=page, description=description, head=head)


def lookup(site, up="", field="lookup"):
    """The lookup field: a dataset code (where the datasets have one), a finding number or a
    word, answered by the findings list."""
    what = "a dataset code, a finding number or a word" if site.code_pattern else "a finding number or a word"
    register = "cases.html" if site.config.get("case_review") else "findings.html"
    return (
        f'<form class="lookup" action="{up}{register}" method="get" role="search">'
        f'<label for="{field}">Look up {what}</label>'
        f'<div class="lookup-row"><input id="{field}" name="q" type="search" placeholder="For example {esc(site.lookup_example)}" '
        'autocomplete="off" spellcheck="false"><button class="button" type="submit">Look up</button></div></form>'
    )


def redirect(site, target, label, up="", fragments=None):
    """An old address: it leads on at once, keeps the query and fragment, and says where it leads."""
    here = up + target
    hash_js = "location.hash"
    default = here
    if fragments:
        hash_js = f"({json.dumps(fragments)}[location.hash] || location.hash)"
        default += fragments.get("", "")
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>Moved: '
        f'{esc(label)}</title><meta name="robots" content="noindex"><link rel="canonical" href="{esc(site.config["site_url"] + target)}">'
        f'<meta http-equiv="refresh" content="0; url={esc(default)}">'
        f"<script>location.replace({json.dumps(here)} + location.search + {hash_js});</script></head>"
        f'<body><p>This page has moved. <a href="{esc(default)}">Continue to {esc(label)}</a>.</p></body></html>\n'
    )


def not_found(site):
    """GitHub Pages serves this page for any missing address, at any depth: its links start
    at the root of the site."""
    up = site.root_path
    body = (
        '<div class="wrap page"><article class="prose"><h1>Page not found</h1>'
        "<p>This address has no page. It may have moved. Findings and contributions keep their numbers, "
        "so you can find them in the lists.</p>"
        + lookup(site, up)
        + f'<p class="actions"><a class="arrow" href="{up}findings.html">All findings</a>'
        f'<a class="arrow" href="{up}feedback.html">Feedback to {esc(site.provider)}</a>'
        f'<a class="arrow" href="{up}contributions.html">All contributions</a>'
        f'<a class="arrow" href="{up}index.html">Overview</a></p></article></div>'
    )
    return shell(site, "Page not found", body, None, up=up, description="This address has no page.")
