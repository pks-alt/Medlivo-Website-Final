# Medlivo website: developer handoff

Read this first. It explains what is in this repository, how it is run and checked, how it is meant to go live, and what is still open. It holds setting names only, never secrets.

## 1. What this repository is

Two things live here, deliberately in one repository:

1. **The static website.** Plain HTML, CSS and JavaScript at the repository root. GitHub Pages publishes `main` (root) as it is. There is no build step.
2. **A small chat and lead service** (`app.py`, `Dockerfile`, `requirements.txt`). A Flask app that runs on Google Cloud Run. It powers the Ask Medlivo chat and receives the website forms.

This repository is separate from Medlivo Recruit AI (the recruiting platform). Do not merge them. The two talk through exactly two narrow connections, described in section 5.

`main` is the single source of truth. Do not create parallel branches or folders for alternate versions; see `README.md` ("One publishing path").

## 2. Run it, check it

- Preview: `python -m http.server 8765` from the repository root, open `http://localhost:8765/`.
- Install check tools once: `python -m pip install -r requirements-dev.txt` then `python -m playwright install chromium`.
- Site checks (all must pass before any merge; CI runs the same):
  `python scripts/verify_site.py`, `verify_home_layout.py`, `verify_solutions_layout.py`, `verify_specialties_layout.py`, `verify_nursing_layout.py`, `verify_rehab_layout.py`, `verify_locum_layout.py`, `verify_jobs_layout.py`. Each takes `--base-url http://localhost:8765/ --output-dir <folder>`.
- Page audit with screenshots at phone, tablet and desktop widths: `python scripts/audit_pages.py --base-url http://localhost:8765/ --output-dir /tmp/audit`. Run it before and after any shared-code change and compare the pictures.
- After an approved change to any page or asset: `python scripts/update_manifest.py --build-id <new id>`, then run the checks. `BUILD.json` records file hashes; two open branches that both change it will conflict, so merge in order and refresh.

### Shared header and footer

The header and footer are written once, in `scripts/partials/header.html` and `footer.html`, and copied into every page between `<!-- @header ... -->` and `<!-- @footer ... -->` markers. To change the menu or footer, edit the partial, run `python scripts/build_shared.py`, then the manifest and the checks. CI fails (`build_shared.py --check`) if a page is out of date. Options on the marker, such as `active="about"`, are described at the top of the script.

## 3. Rules for public content

- No em dashes in website copy.
- Only root pages and local assets. No preview, backup or alternate folders.
- Never show on the public site: weekly pay, bill or pay rates, client or facility names, recruiter email addresses, MSP or VMS program names. The only email address on the site is the shared inbox. (`audit_pages.py` checks for these.)
- Never ask for or accept patient information (PHI) in forms or chat.

## 4. Pieces and where they run

| Piece | Where | Notes |
|---|---|---|
| Static site | GitHub Pages, `main` / root | Preview address `https://pks-alt.github.io/Medlivo-Website-Final/` |
| Chat and lead service | Cloud Run service `medlivo-ai-agent`, project `noble-network-433321-a2`, region `us-west1` | Deploy from this repository's `Dockerfile`; redeploy it whenever `app.py` changes |
| Public jobs file | `https://storage.googleapis.com/medlivo-site-jobs/jobs.json` | Written hourly by Recruit AI; see section 5 |
| Lead record | A Google Sheet, tabs "Client Leads" and "Clinician Leads" | Sheet ID is in `app.py`; the service writes with its own Google identity |

Service endpoints: `POST /api/chat`, `POST /api/leads/client`, `POST /api/leads/clinician`, and a legacy `POST /api/medlivo-agent`. The browser code calls the service at the `API_BASE` address near the top of `assets/js/medlivo-agent.js` and `assets/js/request-staff-1.js`. If the service address ever changes, update both files.

Cloud Run settings (names only):

- `ANTHROPIC_API_KEY`: secret. Without it the chat gives a safe fallback reply that still collects contact details. It needs prepaid credit in the Anthropic Console; turn on a low-balance alert.
- `ANTHROPIC_MODEL`: optional, defaults in `app.py`.
- `RECRUIT_AI_URL` and `RECRUIT_AI_LEADS_TOKEN` (secret): enable the lead hand-off to Recruit AI. If either is missing, nothing is sent and nothing breaks.
- `GOOGLE_SHEET_ID`, `PUBLIC_JOBS_URL`, `MAX_REQUESTS_PER_MINUTE`: optional overrides.

Protections already in `app.py`: an allow-list of browser origins (`ALLOWED_ORIGINS`: the two medlivo.com addresses and the github.io preview), and a per-visitor rate limit. After cutover, consider removing the github.io origin.

## 5. The two connections to Recruit AI

1. **Jobs, one way.** Recruit AI imports jobs from JobDiva (read only), filters them, and every hour publishes `jobs.json` with a fixed list of safe fields (title, profession, specialty, division, city, state, employment type, care setting, start date, contract weeks, shift, hours per week). Job ids are scrambled one way so they cannot be traced back. The website only reads this file. The file carries `generated_at`; `assets/js/search-jobs-3.js` hides the list and shows a notice if the file is missing or older than 6 hours.
2. **Leads, server to server.** After a lead is saved to the Sheet, `app.py` also sends it to Recruit AI (`POST /internal/website-leads`) in the background, signed with the service's Google identity plus a shared token. A failure never affects the visitor or the Sheet and logs only the lead reference. Recruiters see these leads on the Website Leads screen in Recruit AI. The Sheet stays the record until that screen is in daily use.

## 6. Career pages (decision: website and Recruit AI go live the same day)

The job search page `search-jobs.html` is the real, new page again. It reads the public jobs file (section 5) and shows a notice instead of a stale list. On each job, **I'm interested** opens a small form (name, email, optional phone and start date). It posts to `/api/leads/clinician` with the job title and job reference, so the lead lands in the "Clinician Leads" Sheet tab and on the Website Leads screen in Recruit AI, where the matching recruiter team picks it up. No resume upload and no patient information is collected on the site; the recruiter collects the resume.

- `careers.html` and `career.html` forward to `search-jobs.html`. Old addresses (`/allied-nursing`, `/rehab`, `/locums-tenens`, `/about-us`, `/blog`) forward to the new pages.
- Recruit AI cannot write to JobDiva (read only, by decision), so applicants no longer enter JobDiva automatically as they did through the old Quick Apply. Recruiters work them from the Website Leads screen and enter them in JobDiva themselves, until a JobDiva write path is approved.
- Applying from the old site stops working when the old site is switched off. Keep the old site reachable for one to two weeks after cutover.

## 7. Going live (for whoever hosts it)

The domain's DNS is managed at Hostinger. Nothing has been changed there. The `CNAME` file and the GitHub Pages custom domain were removed on purpose until cutover, because while set, GitHub redirects the preview address to the live domain.

Suggested plan, with the unknowns flagged:

1. **Before touching DNS**, save a screenshot or export of every current DNS record. This is the rollback copy.
2. **Old site.** Leave it untouched until the new site and Recruit AI have worked for one to two weeks, so the rollback stays one DNS change. After that, retire it. Existing Job Alert subscribers and the old career-page search rankings are not moved automatically; decide whether to keep a redirect plan for the old career URLs.
3. **New site.** Add a `CNAME` file containing `www.medlivo.com`, set the custom domain in GitHub Settings, Pages, and enforce HTTPS once the certificate is issued. DNS: `www` as a CNAME to `pks-alt.github.io`; the bare domain with the four GitHub Pages A records (185.199.108.153, 185.199.109.153, 185.199.110.153, 185.199.111.153). The bare domain then redirects to `www`.
4. **Do not touch** MX, SPF, DKIM, DMARC or any other email record.
5. **After the switch**: open every page; submit one clearly fake lead (for example "TEST Company, test@example.com") and delete the row afterwards; ask the chat for a job; click Search Jobs and run a real Quick Apply test on the old job search; click I'm interested on one job with a clearly fake lead and confirm it appears on the Website Leads screen in Recruit AI; check the Search Console and sitemap.
6. **Rollback**: restore the saved DNS records. The old site is untouched until you cancel it; keep it for at least one to two weeks. A merged change in this repository can be undone with GitHub's Revert button.

## 8. Known gaps and next steps

- Applications into JobDiva from the new career pages (section 6): today recruiters enter them from the Website Leads screen. Resume upload and Job Alerts from the old site are not rebuilt yet.
- An automatic alert when the hourly jobs publish fails (Recruit AI side). The stale-list guard already protects visitors.
- Heading order is now clean on every page (checked by `audit_pages.py`).
- CSS consolidation (optional, after launch): header, footer and brand colors are now shared. What remains is that each page has its own large stylesheet (about 700 KB in total) with many repeated rules and about 380 `!important` overrides. Automatic de-duplication was tried and is not safe: the rules look identical but depend on the order they appear in each file, and moving them changed the look of the header buttons. The safe way is to rewrite one page group at a time and compare with the audit screenshots. It does not affect how the site looks or works today.
- Start dates are empty on most jobs in the feed; that is a data issue in the source feed, not the site.

## 9. Ownership

The owner reviews and merges every change. Pull requests need the checks above to pass. Please keep secrets out of the repository and out of pull request text.
