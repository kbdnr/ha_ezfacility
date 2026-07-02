#!/usr/bin/env python3
"""Capture an EZFacility self-service session cookie for the HA integration.

WHAT THIS DOES:
Opens a real, visible browser window pointed at your gym's login page.
YOU log in normally -- type your username/password, check "Remember Me",
and complete the "Log In" click (and any CAPTCHA/verification) yourself,
exactly like you would any other day. Once the browser reaches the
post-login schedule/dashboard page, this script just reads the cookies
your browser already has and prints them, along with your ClientId and
LocationId (pulled from the first Sessions/FilterResults call your
browser makes), so you can paste them into the Home Assistant
integration's config flow.

WHAT THIS DOES NOT DO:
It does not touch the login form programmatically, does not fill in your
password, and does not attempt to solve or bypass reCAPTCHA in any way.
All of that is done by you, the human, in the visible browser window.

USAGE:
    pip install playwright
    playwright install chromium
    python capture_session.py https://yourgym.ezfacility.com

Run this on your own laptop/desktop (somewhere with a display), not on
your Home Assistant host.
"""
from __future__ import annotations

import json
import sys

from playwright.sync_api import sync_playwright


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python capture_session.py https://yourgym.ezfacility.com")
        sys.exit(1)

    base_url = sys.argv[1].rstrip("/")
    login_url = f"{base_url}/login"

    captured: dict[str, str] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        def on_request(request):
            if request.method == "POST" and "/Sessions/FilterResults" in request.url:
                post_data = request.post_data or ""
                for pair in post_data.split("&"):
                    if pair.startswith("ClientId="):
                        captured["client_id"] = pair.split("=", 1)[1]
                    if pair.startswith("LocationId="):
                        captured["location_id"] = pair.split("=", 1)[1]

        page.on("request", on_request)

        print(f"Opening {login_url} ...")
        print("Please log in normally in the browser window that just opened.")
        print("Check 'Remember Me' for a longer-lived session.")
        print("After logging in, click into the Sessions/schedule page once")
        print("so this script can see your ClientId/LocationId, then come back here.")
        page.goto(login_url)

        input("\nPress Enter here once you're logged in and have viewed the Sessions page...")

        cookies = context.cookies(base_url)
        cookie_str = "; ".join(f"{c['name']}={c['value']}" for c in cookies)

        print("\n=== Paste these into the Home Assistant integration setup ===")
        print(f"Base URL:     {base_url}")
        print(f"Cookie:       {cookie_str}")
        print(f"Client ID:    {captured.get('client_id', '<not captured - visit Sessions page>')}")
        print(f"Location ID:  {captured.get('location_id', '<not captured - visit Sessions page>')}")
        print("===============================================================\n")

        save = input("Also save these to session.json in this folder? [y/N] ")
        if save.strip().lower() == "y":
            with open("session.json", "w") as f:
                json.dump(
                    {
                        "base_url": base_url,
                        "cookie": cookie_str,
                        "client_id": captured.get("client_id", ""),
                        "location_id": captured.get("location_id", ""),
                    },
                    f,
                    indent=2,
                )
            print("Saved to session.json -- keep this file private, it's equivalent to your login.")

        browser.close()


if __name__ == "__main__":
    main()
