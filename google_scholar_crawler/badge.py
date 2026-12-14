"""Refresh the homepage badge from the public Google Scholar profile."""
import argparse
import html
import json
import os
from pathlib import Path
import re
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    # Consent and bot-check redirects are failures, not alternate sources.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def citation_total(page):
    if re.search(r'id=["\']gs_captcha_ccl|id=["\']captcha-form|unusual traffic', page, re.I):
        raise ValueError("Google Scholar did not serve the public profile")
    profile = re.search(r'<[^>]+\bid=["\']gsc_prf_in["\']', page, re.I)
    table = re.search(r'<table\b[^>]*\bid=["\']gsc_rsb_st["\'][^>]*>(.*?)</table>', page, re.I | re.S)
    if not profile or not table:
        raise ValueError("Missing verified profile metrics table")
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', table[1], re.I | re.S):
        cells = [
            html.unescape(re.sub(r'<[^>]+>', '', cell)).strip()
            for cell in re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.I | re.S)
        ]
        if len(cells) == 3 and cells[0] == "Citations":
            if re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", cells[1]):
                return int(cells[1].replace(",", ""))
            break
    raise ValueError("Citations (All) missing or invalid")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--html", type=Path, help="Use a saved profile to test parsing offline")
    args = parser.parse_args()
    if args.html:
        page = args.html.read_text(encoding="utf-8", errors="replace")
    else:
        scholar_id = os.environ.get("GOOGLE_SCHOLAR_ID", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{12}", scholar_id):
            raise SystemExit("Missing or invalid GOOGLE_SCHOLAR_ID")
        url = f"https://scholar.google.com/citations?user={scholar_id}&hl=en"
        req = Request(url, headers={"User-Agent": "CitationBadgeUpdater/1.0"})
        limit = 2 * 1024 * 1024
        with build_opener(NoRedirect()).open(req, timeout=15) as response:
            data = response.read(limit + 1)
            if len(data) > limit or response.headers.get_content_type() != "text/html":
                raise ValueError("Unexpected Scholar response")
            page = data.decode(response.headers.get_content_charset() or "utf-8", errors="replace")

    total = citation_total(page)
    if total == 0:
        raise ValueError("Unexpected zero for an established profile; keeping the existing badge")
    value = {"schemaVersion": 1, "label": "citations", "message": str(total)}
    args.output.write_text(json.dumps(value) + "\n", encoding="utf-8")
    print(f"Google Scholar citations (All): {total:,}")


if __name__ == "__main__":
    main()
