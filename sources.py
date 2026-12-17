# -*- coding: utf-8 -*-
"""Fetch IPO announcements from exchange and public Telegram sources."""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from parser import parse_ipo_announcement

LOGGER = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IPOAlertBot/1.1; +https://github.com/)",
    "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.7",
}
# Short connection timeout avoids spending nearly a minute on an unreachable
# Iranian host. Read timeout is separate because some pages respond slowly.
TIMEOUT = (5, 12)

SOURCE_PRIORITIES = {
    "tsetmc_supervisor_message": 5,
    "farabourse_telegram": 4,
    "tse_ipo_portal": 5,
    "agah_moshaver_telegram": 4,
    "arzeh1avalieh_telegram": 3,
    "sdbroker_telegram": 3,
}


def _session() -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)
    retry = Retry(
        total=1,
        connect=1,
        read=0,
        status=1,
        backoff_factor=0.3,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=8)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _market_from_text(text: str, default_market: str | None = None) -> str:
    normalized = text.replace("ي", "ی").replace("ك", "ک")
    if re.search(r"فرابورس", normalized):
        return "فرابورس"
    if re.search(r"بورس\s*تهران|بورس\s+اوراق\s+بهادار\s+تهران", normalized):
        return "بورس تهران"
    return default_market or "نامشخص"


def _official_link(text_node) -> str | None:
    for anchor in text_node.select("a[href]"):
        href = anchor.get("href", "")
        host = urlparse(href).netloc.lower()
        if host.endswith(("ifb.ir", "tse.ir", "tsetmc.com")):
            return href
    return None


def fetch_telegram_channel(
    channel: str,
    *,
    source_name: str,
    source_kind: str,
    source_priority: int,
    default_market: str | None = None,
    session: requests.Session | None = None,
) -> list[dict]:
    """Read the public Telegram web preview and parse recent channel posts."""
    session = session or _session()
    page_url = f"https://t.me/s/{channel}"
    response = session.get(page_url, timeout=TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    results: list[dict] = []
    seen_posts: set[str] = set()
    for wrapper in soup.select(".tgme_widget_message_wrap"):
        message = wrapper.select_one(".tgme_widget_message")
        body = wrapper.select_one(".tgme_widget_message_text")
        if not message or not body:
            continue

        text = body.get_text("\n", strip=True)
        post_id = str(message.get("data-post", "")).strip()
        if post_id and post_id in seen_posts:
            continue
        if post_id:
            seen_posts.add(post_id)
        post_url = f"https://t.me/{post_id}" if post_id else page_url
        source_url = _official_link(body) or post_url

        item = parse_ipo_announcement(
            text,
            market=_market_from_text(text, default_market),
            source_name=source_name,
            source_url=source_url,
            source_kind=source_kind,
        )
        if item:
            item["post_url"] = post_url
            item["source_priority"] = source_priority
            results.append(item)

    LOGGER.info("%s: %d candidate IPO notice(s)", source_name, len(results))
    return results


def fetch_farabourse(session: requests.Session | None = None) -> list[dict]:
    """Read the public Farabourse Media Telegram channel."""
    return fetch_telegram_channel(
        "farabourse_media",
        source_name="فرابورس مدیا (کانال عمومی)",
        source_kind="farabourse_telegram",
        source_priority=SOURCE_PRIORITIES["farabourse_telegram"],
        default_market="فرابورس",
        session=session,
    )


def fetch_arzeh1avalieh(session: requests.Session | None = None) -> list[dict]:
    """Read the IPO-specialist public channel with structured offer notices."""
    return fetch_telegram_channel(
        "Arzeh1avalieh",
        source_name="کانال عرضه اولیه (@Arzeh1avalieh)",
        source_kind="arzeh1avalieh_telegram",
        source_priority=SOURCE_PRIORITIES["arzeh1avalieh_telegram"],
        session=session,
    )


def fetch_agah_moshaver(session: requests.Session | None = None) -> list[dict]:
    """Read AGAH's public investor-information channel."""
    return fetch_telegram_channel(
        "AgahMoshaver",
        source_name="آوای آگاه (@AgahMoshaver)",
        source_kind="agah_moshaver_telegram",
        source_priority=SOURCE_PRIORITIES["agah_moshaver_telegram"],
        session=session,
    )


def fetch_sdbroker(session: requests.Session | None = None) -> list[dict]:
    """Read Sarmaye Danesh brokerage's public Telegram channel."""
    return fetch_telegram_channel(
        "sdbroker",
        source_name="کارگزاری سرمایه و دانش (@sdbroker)",
        source_kind="sdbroker_telegram",
        source_priority=SOURCE_PRIORITIES["sdbroker_telegram"],
        session=session,
    )


def fetch_tsetmc_market_messages(session: requests.Session | None = None) -> list[dict]:
    """Read recent market-supervision messages from TSETMC."""
    session = session or _session()
    session.headers.update({
        "Referer": "https://www.tsetmc.com/",
        "Origin": "https://www.tsetmc.com",
        "Accept": "application/json,text/plain,*/*",
    })
    results: list[dict] = []
    successful_flows = 0
    markets = [(1, "بورس تهران"), (2, "فرابورس")]

    for flow, market in markets:
        api_url = f"https://cdn.tsetmc.com/api/Msg/GetMsgByFlow/{flow}/100"
        try:
            response = session.get(api_url, timeout=TIMEOUT)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("msg"), list):
                raise ValueError(f"Unexpected TSETMC message response for flow={flow}")
            messages = payload["msg"]
            successful_flows += 1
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
                item["source_priority"] = SOURCE_PRIORITIES["tsetmc_supervisor_message"]
                results.append(item)

    if successful_flows == 0:
        raise requests.ConnectionError("Both TSETMC market-message endpoints were unavailable")
    if successful_flows < len(markets):
        LOGGER.warning("TSETMC messages only partially available (%d/%d flows)", successful_flows, len(markets))
    LOGGER.info("TSETMC supervisor messages: %d dated IPO notice(s)", len(results))
    return results


def fetch_tse_ipo_portal(session: requests.Session | None = None) -> list[dict]:
    """Best-effort scan of TSE's dedicated IPO portal.

    GitHub-hosted runners may not be able to establish a connection to this
    Iranian host. This source is intentionally optional and uses short timeouts.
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
        if len(urls) >= 6:
            break

    results: list[dict] = []
    for page_url in urls:
        try:
            page = session.get(page_url, timeout=TIMEOUT)
            page.raise_for_status()
            page_soup = BeautifulSoup(page.text, "html.parser")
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
                item["source_priority"] = SOURCE_PRIORITIES["tse_ipo_portal"]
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
        ("TSETMC supervisor messages", fetch_tsetmc_market_messages),
        ("Farabourse Telegram", fetch_farabourse),
        ("AGAH Telegram", fetch_agah_moshaver),
        ("SDBroker Telegram", fetch_sdbroker),
        ("Arzeh1avalieh Telegram", fetch_arzeh1avalieh),
        ("TSE IPO portal (optional)", fetch_tse_ipo_portal),
    ]
    for name, function in checks:
        try:
            events.extend(function())
            successes += 1
        except requests.RequestException as exc:
            message = f"{name}: {type(exc).__name__}: {exc}"
            errors.append(message)
        except Exception as exc:  # Fail one source without stopping the others.
            message = f"{name}: {type(exc).__name__}: {exc}"
            errors.append(message)
            LOGGER.exception("Unexpected source error: %s", name)
    LOGGER.info("Source checks completed: %d/%d successful", successes, len(checks))
    return events, successes, errors
