#!/usr/bin/env python3
"""Page-by-page audit: screenshots plus quick quality checks. Read-only; submits nothing.

Usage (site served locally, e.g. python -m http.server 8765):
  python scripts/audit_pages.py --base-url http://localhost:8765/ --output-dir /tmp/audit

Writes <output-dir>/audit.json, <output-dir>/audit.md and screenshots/<page>-<width>.png.
Use the screenshots as the "before" baseline when cleaning up shared code: after a change,
run it again and compare the pictures.
"""
import argparse, json, re, sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WIDTHS = [390, 820, 1440]
SAMPLE_JOBS = {"generated_at": None, "count": 0, "jobs": []}
# Words that must not appear in public copy (README: pay, client names and recruiter emails stay private; the general terms MSP/VMS are fine, only named programs are not).
BANNED = [r"weekly pay", r"bill rate", r"pay rate"]
ALLOWED_EMAILS = {"hello@medlivo.com"}


def real_pages():
    """Root pages that carry content. Forwarding stubs (meta refresh) and the 404 page are skipped."""
    pages = []
    for p in sorted(ROOT.glob("*.html")):
        text = p.read_text(encoding="utf-8")
        if 'http-equiv="refresh"' in text or p.name == "404.html":
            continue
        pages.append(p.name)
    return pages


def static_checks(name):
    html = (ROOT / name).read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    issues = []
    title = (soup.title.string or "").strip() if soup.title else ""
    if not title:
        issues.append("missing <title>")
    elif len(title) > 65:
        issues.append(f"title is {len(title)} characters (over 65)")
    desc = soup.find("meta", attrs={"name": "description"})
    if not desc or not (desc.get("content") or "").strip():
        issues.append("missing meta description")
    if not soup.find("link", rel="canonical"):
        issues.append("missing canonical link")
    h1s = soup.find_all("h1")
    if len(h1s) != 1:
        issues.append(f"{len(h1s)} <h1> elements (should be 1)")
    last = 0
    for h in soup.find_all(re.compile(r"^h[1-6]$")):
        level = int(h.name[1])
        if last and level > last + 1:
            issues.append(f"heading jumps from h{last} to h{level}: {h.get_text(' ', strip=True)[:40]!r}")
            break
        last = level
    for img in soup.find_all("img"):
        if img.get("alt") is None:
            issues.append(f"image without alt text: {img.get('src')}")
    for a in soup.find_all("a"):
        href = (a.get("href") or "").strip()
        if not href or href == "#":
            issues.append(f"link with no destination: {a.get_text(' ', strip=True)[:40]!r}")
            continue
        parts = urlsplit(href)
        if parts.scheme in ("http", "https", "mailto", "tel") or href.startswith("#"):
            if parts.scheme == "mailto":
                addr = parts.path.lower()
                if addr not in ALLOWED_EMAILS:
                    issues.append(f"email address other than the shared inbox: {addr}")
            continue
        target = parts.path or ""
        if target and not (ROOT / target).exists():
            issues.append(f"link to a file that does not exist: {href}")
    for ref in re.findall(r'(?:src|href)="((?:assets)/[^"?#]+)', html):
        if not (ROOT / ref).exists():
            issues.append(f"missing asset: {ref}")
    visible = soup.get_text(" ", strip=True)
    if "—" in visible:
        issues.append(f"{visible.count(chr(0x2014))} em dash(es) in page text")
    for pattern in BANNED:
        if re.search(pattern, visible, re.I):
            issues.append(f"copy rule: found '{pattern}'")
    return issues


def browser_checks(base_url, name, out):
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in WIDTHS:
            page = browser.new_page(viewport={"width": width, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)[:160]))
            page.on("console", lambda m: errors.append("console: " + m.text[:160]) if m.type == "error" else None)
            # Keep the audit self-contained: no job feed, nothing outside this site.
            host = urlsplit(base_url).netloc

            def only_this_site(route):
                url = route.request.url
                if urlsplit(url).netloc == host or url.startswith("data:"):
                    route.fallback()
                else:
                    route.abort()

            page.route("**/*", only_this_site)
            page.route("**/medlivo-site-jobs/jobs.json", lambda r: r.fulfill(
                status=200, content_type="application/json", body=json.dumps(SAMPLE_JOBS),
                headers={"access-control-allow-origin": "*"}))
            response = page.goto(urljoin(base_url, name), wait_until="networkidle")
            page.wait_for_timeout(400)
            info = page.evaluate("""() => ({
                overflow: document.documentElement.scrollWidth > innerWidth,
                scrollWidth: document.documentElement.scrollWidth,
                brokenImages: [...document.images].filter(i => i.complete && i.naturalWidth === 0).map(i => i.getAttribute('src')),
                smallTap: [...document.querySelectorAll('a,button')].filter(e => { const r = e.getBoundingClientRect();
                    return r.width > 0 && r.height > 0 && (r.height < 24 || r.width < 24) && getComputedStyle(e).visibility !== 'hidden'; }).length,
                height: document.documentElement.scrollHeight })""")
            shot = out / "screenshots" / f"{Path(name).stem}-{width}.png"
            page.screenshot(path=str(shot), full_page=True)
            rows.append({"page": name, "width": width, "status": response.status if response else None,
                         "errors": [e for e in errors if "ERR_FAILED" not in e and "net::" not in e],
                         **info, "screenshot": str(shot.relative_to(out))})
            page.close()
        browser.close()
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--pages", nargs="*", help="limit to these page files")
    args = ap.parse_args()
    out = Path(args.output_dir)
    (out / "screenshots").mkdir(parents=True, exist_ok=True)
    pages = args.pages or real_pages()
    report = []
    for name in pages:
        issues = static_checks(name)
        rows = browser_checks(args.base_url, name, out)
        for r in rows:
            if r["status"] != 200:
                issues.append(f"{r['width']}px: HTTP {r['status']}")
            if r["overflow"]:
                issues.append(f"{r['width']}px: sideways scrolling (content is {r['scrollWidth']}px wide)")
            if r["errors"]:
                issues.append(f"{r['width']}px: browser errors {r['errors'][:2]}")
            for src in r["brokenImages"]:
                issues.append(f"{r['width']}px: broken image {src}")
        css = sorted(set(re.findall(r'assets/css/([a-z0-9.-]+\.css)', (ROOT / name).read_text(encoding="utf-8"))))
        size = sum((ROOT / "assets/css" / c).stat().st_size for c in css if (ROOT / "assets/css" / c).exists())
        issues = list(dict.fromkeys(issues))
        report.append({"page": name, "issues": issues, "css_files": css, "css_bytes": size, "runs": rows})
    (out / "audit.json").write_text(json.dumps(report, indent=2))
    lines = ["# Page audit", "", "| Page | Issues | CSS loaded |", "|---|---|---|"]
    for r in report:
        lines.append(f"| {r['page']} | {len(r['issues'])} | {r['css_bytes'] // 1024} KB in {len(r['css_files'])} files |")
    for r in report:
        lines += ["", f"## {r['page']}"] + ([f"- {i}" for i in r["issues"]] or ["- no issues found"])
    (out / "audit.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:4 + len(report)]))
    print("Details:", out / "audit.md")


if __name__ == "__main__":
    sys.exit(main())
