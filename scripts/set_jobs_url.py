#!/usr/bin/env python3
"""Point the Search Jobs page at the job site. Usage: python3 scripts/set_jobs_url.py https://jobs.medlivo.com/search-jobs"""
import re, sys
url = sys.argv[1] if len(sys.argv) > 1 else ""
if not re.fullmatch(r"https://[A-Za-z0-9.-]+\.medlivo\.com/[A-Za-z0-9/_-]*", url):
    raise SystemExit("Give a full https://<name>.medlivo.com/<path> address")
text = open("search-jobs.html", encoding="utf-8").read()
text = re.sub(r'(content="0; url=)[^"]*(")', lambda m: m.group(1) + url + m.group(2), text)
text = re.sub(r'(rel="canonical" href=")[^"]*(")', lambda m: m.group(1) + url + m.group(2), text)
text = re.sub(r'(<a href=")[^"]*(">Continue)', lambda m: m.group(1) + url + m.group(2), text)
text = re.sub(r'location\.replace\("[^"]*"', 'location.replace("' + url + '"', text)
open("search-jobs.html", "w", encoding="utf-8").write(text)
print("search-jobs.html now points to", url)
