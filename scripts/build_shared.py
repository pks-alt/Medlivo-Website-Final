"""Rebuild the shared site header and footer on every page from one source.

The header and footer text lives once, in scripts/partials/. Each page marks
where they go:

    <!-- @header active="about" -->  ...  <!-- @/header -->
    <!-- @footer id -->               ...  <!-- @/footer -->

Header options (all optional):
    active    one of: solutions, specialties, nursing, rehab, locum, jobs,
              about, contact, request
    division  adds ?division=<value> to the Search Jobs and Request Staff buttons
Footer option:
    id        adds id="contact" to the footer (used by pages that link to #contact)

Usage:
    python scripts/build_shared.py          rewrite pages
    python scripts/build_shared.py --check  fail if any page is out of date
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTIALS = ROOT / "scripts" / "partials"
HEADER = (PARTIALS / "header.html").read_text(encoding="utf-8").rstrip("\n")
FOOTER = (PARTIALS / "footer.html").read_text(encoding="utf-8").rstrip("\n")

MARK = re.compile(
    r'<!-- @(header|footer)([^>]*?)-->\n.*?\n<!-- @/\1 -->', re.S)


def sub1(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"header template changed: expected one of {old!r}")
    return text.replace(old, new)


def header(opts):
    h = HEADER
    a = re.search(r'active="([\w-]+)"', opts)
    active = a.group(1) if a else None
    trigger = 'class="nav-drop-trigger"'
    item = lambda page: (f'<a href="{page}.html">', f'<a class="active" href="{page}.html">')
    if active == "solutions":
        h = sub1(h, '<a href="workforce-solutions.html">Solutions', '<a class="active" href="workforce-solutions.html">Solutions')
    elif active in ("specialties", "nursing", "rehab", "locum"):
        h = sub1(h, trigger, 'class="nav-drop-trigger active"')
        page = {"nursing": "nursing-allied", "rehab": "rehabilitation", "locum": "locum-tenens"}.get(active)
        if page:
            h = sub1(h, *item(page))
    elif active == "jobs":
        h = sub1(h, '<a href="search-jobs.html">For Clinicians', '<a class="active" href="search-jobs.html">For Clinicians')
        h = sub1(h, 'class="btn btn-outline" href="search-jobs.html"', 'class="btn btn-outline active" href="search-jobs.html"')
    elif active == "about":
        h = sub1(h, '<a href="about.html">About', '<a class="active" href="about.html">About')
    elif active == "contact":
        h = sub1(h, '<a href="contact.html">Contact', '<a class="active" href="contact.html">Contact')
    elif active == "request":
        h = sub1(h, 'class="btn btn-green" href="request-staff.html"', 'class="btn btn-green active-cta" href="request-staff.html" aria-current="page"')
    elif active:
        raise SystemExit(f"unknown active value {active!r}")
    d = re.search(r'division="([^"]+)"', opts)
    if d:
        h = sub1(h, 'btn-outline" href="search-jobs.html"', f'btn-outline" href="search-jobs.html?division={d.group(1)}"')
        h = sub1(h, 'btn-green" href="request-staff.html"', f'btn-green" href="request-staff.html?division={d.group(1)}"')
    return h


def footer(opts):
    return FOOTER.replace("{{id}}", ' id="contact"' if re.search(r'\bid\b', opts) else "")


def render(text):
    def repl(m):
        kind, opts = m.group(1), m.group(2)
        body = header(opts) if kind == "header" else footer(opts)
        return f'<!-- @{kind}{opts}-->\n{body}\n<!-- @/{kind} -->'
    return MARK.sub(repl, text)


def main():
    check = "--check" in sys.argv
    stale = []
    for page in sorted(ROOT.glob("*.html")):
        text = page.read_text(encoding="utf-8")
        if "<!-- @header" not in text and "<!-- @footer" not in text:
            continue
        new = render(text)
        if new != text:
            stale.append(page.name)
            if not check:
                page.write_text(new, encoding="utf-8")
    if check and stale:
        raise SystemExit("Out of date (run python scripts/build_shared.py): " + ", ".join(stale))
    print(("Up to date." if check else "Rebuilt: " + (", ".join(stale) or "nothing to change")))


if __name__ == "__main__":
    main()
