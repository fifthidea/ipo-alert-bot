# -*- coding: utf-8 -*-
"""Fetch public IPO announcement pages from exchange sources."""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from parser import parse_ipo_announcement

LOGGER = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IPOAlertBot/1.0; +https://github.com/)",
    "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.7",
}
TIMEOUT = 25


def _session() -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)
    return session


def fetch_farabourse(session: requests.Session | None = None) -> list[dict]:
    """Read the public web preview of Farabourse Media Telegram channel.

    The channel's about text links to ifb.ir, the official Farabourse website.
    We treat it as a discovery channel; the message link and official document
    link are retained in every alert.
    """
    session = session or _session()
    channel = "farabourse_media"
    url = f"https://t.me/s/{channel}"
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    results: list[dict] = []
    wrappers = soup.select(".tgme_widget_message_wrap")
    for wrapper in wrappers:
        message = wrapper.select_one(".tgme_widget_message")
        body = wrapper.select_one(".tgme_widget_message_text")
        if not message or not body:
            continue

        text = body.get_text("\n", strip=True)
        post_id = message.get("data-post", "")
        post_url = f"https://t.me/{post_id}" if post_id else url

        official_url = None
        for anchor in body.select("a[href]"):
            href = anchor.get("href", "")
            host = urlparse(href).netloc.lower()
            if host.endswith("ifb.ir"):
                official_url = href
                break
        source_url = official_url or post_url

        item = parse_ipo_announcement(
            text,
            market="فرابورس",
            source_name="فرابورس مدیا (کانال عمومی)",
            source_url=source_url,
            source_kind="farabourse_telegram",
        )
        if item:
            item["post_url"] = post_url
            results.append(item)

    LOGGER.info("Farabourse public channel: %d candidate IPO notice(s)", len(results))
    return results



def fetch_tsetmc_market_messages(session: requests.Session | None = None) -> list[dict]:
    """Read recent supervisor messages for both stock markets from TSETMC.

    The public CDN endpoint is widely used but is not a documented stability-
    guaranteed API. Its messages are market-supervision notices; use them as a
    discovery source and open the official notice before acting.
    """
    session = session or _session()
    session.headers.update({
        "Referer": "https://www.tsetmc.com/",
        "Origin": "https://www.tsetmc.com",
        "Accept": "application/json,text/plain,*/*",
    })
    results: list[dict] = []
    markets = [(1, "بورس تهران"), (2, "فرابورس")]

    for flow, market in markets:
        api_url = f"https://cdn.tsetmc.com/api/Msg/GetMsgByFlow/{flow}/100"
        try:
            response = session.get(api_url, timeout=TIMEOUT)
            response.raise_for_status()
            payload = response.json()
            messages = payload.get("msg", []) if isinstance(payload, dict) else []
            if not isinstance(messages, list):
                raise ValueError(f"Unexpected TSETMC message response for flow={flow}")
        except (requests.RequestException, ValueError) as exc:
            LOGGER.warning("Could not read TSETMC messages for %s (flow=%s): %s", market, flow, exc)
            continue

        for row in messages:
            if not isinstance(row, dict):
                continue
            title = str(row.get("tseTitle") or row.get("title") or "").strip()
            description = str(row.get("tseDesc") or row.get("description") or row.get("content") or "").strip()
            text = f"{title}\n{description}".strip()
            message_id = row.get("tseMsgIdn") or row.get("id")
            # Prefer an official direct link embedded in the notice text.
            source_url = "https://www.tsetmc.com/MsgTop"
            for candidate in re.findall(r"https?://[^\s<>\"']+", text):
                candidate = candidate.rstrip(".,؛،)")
                host = urlparse(candidate).netloc.lower()
                if host.endswith(("tse.ir", "ifb.ir", "tsetmc.com")):
                    source_url = candidate
                    break

            item = parse_ipo_announcement(
                text,
                market=market,
                source_name=f"پیام ناظر {market} در TSETMC",
                source_url=source_url,
                source_kind="tsetmc_supervisor_message",
            )
            if item:
                item["message_id"] = str(message_id or "")
                results.append(item)

    LOGGER.info("TSETMC supervisor messages: %d dated IPO notice(s)", len(results))
    return results

def fetch_tse_ipo_portal(session: requests.Session | None = None) -> list[dict]:
    """Best-effort scan of TSE's dedicated IPO portal.

    The portal primarily hosts issuer dossiers and pre-IPO information; it may
    not expose the final sale notice/date in crawlable HTML. Therefore this
    adapter deliberately alerts only when it finds an explicit IPO date in
    visible page text. An empty result does NOT prove that TSE has no upcoming IPO.
    """
    session = session or _session()
    base_url = "https://ipo.tse.ir/"
    response = session.get(base_url, timeout=TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    urls = [base_url]
    for anchor in soup.select("a[href]"):
        href = urljoin(base_url, anchor.get("href", ""))
        parsed = urlparse(href)
        if parsed.netloc.endswith("ipo.tse.ir") and (
            "dossier" in parsed.path.lower() or "عرضه" in anchor.get_text(" ", strip=True)
        ):
            if href not in urls:
                urls.append(href)
        if len(urls) >= 12:
            break

    results: list[dict] = []
    for page_url in urls:
        try:
            page = session.get(page_url, timeout=TIMEOUT)
            page.raise_for_status()
            page_soup = BeautifulSoup(page.text, "html.parser")
            # Script/style text is not useful for announcement parsing.
            for tag in page_soup(["script", "style", "noscript"]):
                tag.decompose()
            text = page_soup.get_text("\n", strip=True)
            item = parse_ipo_announcement(
                text,
                market="بورس تهران",
                source_name="پورتال عرضه اولیه بورس تهران",
                source_url=page_url,
                source_kind="tse_ipo_portal",
            )
            if item:
                results.append(item)
        except requests.RequestException as exc:
            LOGGER.warning("Could not read TSE portal page %s: %s", page_url, exc)

    LOGGER.info("TSE IPO portal: %d explicit dated offer notice(s)", len(results))
    return results


def fetch_all_sources() -> tuple[list[dict], int, list[str]]:
    """Return (events, successful_source_count, error_messages)."""
    events: list[dict] = []
    successes = 0
    errors: list[str] = []
    checks = [
        ("Farabourse Telegram", fetch_farabourse),
        ("TSETMC supervisor messages", fetch_tsetmc_market_messages),
        ("TSE IPO portal", fetch_tse_ipo_portal),
    ]
    for name, function in checks:
        try:
            events.extend(function())
            successes += 1
        except Exception as exc:  # Fail one source without stopping the other.
            message = f"{name}: {type(exc).__name__}: {exc}"
            errors.append(message)
            LOGGER.exception("Source check failed: %s", name)
    return events, successes, errors
