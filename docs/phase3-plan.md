# Phase 3 plan: independent discovery

**Status: plan only. No Phase 3 code until the Phase 2 checklist passes**
(Docker Compose stack and GitHub Actions both run and green).

## Build order

Each step ends with tests that pass before the next starts.

| Step | Builds | Done when |
| --- | --- | --- |
| 1 | Celery worker and beat; film catalogue with source and date on every fact | Imports from recorded samples are repeatable and create no duplicates |
| 2 | Release tracking: upcoming, released, first-week window | A date change moves the monitoring window |
| 3 | Simulated piracy site (invented films, posters and pages) | Covers matches, near-misses, trailers, old films, redirects and hostile pages |
| 4 | Isolated fetcher: own container, no database credentials | SSRF tests refuse private and reserved addresses, DNS rebinding and bad redirects; size and time limits hold |
| 5 | Source adapter interface, Movierulz parser, scheduler | Sweeps run on schedule against the simulator only |
| 6 | Detection with stored reasons for each score | A title match alone never reaches "suspected"; results measured on a labelled synthetic set |
| 7 | Review queue (API and a first web page) | Only a person can confirm or dismiss; every decision is audited |
| 8 | Evidence with hashes and custody record; investigator notifications | Tampering is detected; one alert per finding; nothing is sent outside the team |

## Fixed rules

- Live access to any piracy site stays switched off until legal advice.
- No bypassing blocks, logins or anti-bot checks. No film downloads.
- No automatic takedown notices.

## Needed from the project owner

1. Legal advice on accessing listed sites, storing screenshots and publishing findings.
2. A list of Kannada releases from the last three months, to measure what the
   public data sources miss.
3. How investigators should be notified: email, or in the app only.
4. Check each data source's terms before step 1. TMDB's free API is for
   non-commercial use.
