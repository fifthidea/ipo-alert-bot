# -*- coding: utf-8 -*-
"""Parsing helpers for Iranian IPO announcements."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any


_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_MONTHS = {
    "فروردین": 1,
    "اردیبهشت": 2,
    "خرداد": 3,
    "تیر": 4,
    "مرداد": 5,
    "شهریور": 6,
    "مهر": 7,
    "آبان": 8,
    "ابان": 8,
    "آذر": 9,
    "اذر": 9,
    "دی": 10,
    "بهمن": 11,
    "اسفند": 12,
}

GENERIC_HASHTAGS = {
    "عرضه_اولیه", "عرضهاولیه", "فرابورس", "بورس", "بورس_تهران",
    "فرابورس_ایران", "اطلاعیه", "خبر", "حراج", "بازار_دوم",
    "بازار_اول", "بازار_نوآفرین", "سهام", "نماد", "گشایش_نماد",
    "پذیره_نویسی", "پذیره‌نویسی", "سرمایه_گذاری", "صندوق",
    "پیام_ناظر", "بازار_سرمایه", "شرکت",
}


def normalize_digits(value: str) -> str:
    return value.translate(_DIGIT_MAP)


def clean_text(value: str) -> str:
    value = normalize_digits(value or "")
    value = value.replace("\u200c", " ").replace("\u200f", " ").replace("\ufeff", "")
    value = value.replace("ي", "ی").replace("ك", "ک")
    value = re.sub(r"[ \t]+", " ", value)
    return value.strip()


def _jalali_to_gregorian(year: int, month: int, day: int) -> date:
    """Convert a Jalali date to Gregorian using the 33-year Jalali cycle.

    This conversion is sufficient for modern Iranian market dates and avoids
    an extra date-conversion dependency in GitHub Actions.
    """
    if not (1 <= month <= 12 and 1 <= day <= 31):
        raise ValueError("invalid Jalali date")
    jy = year - 979
    jm = month - 1
    jd = day - 1
    j_day_no = 365 * jy + (jy // 33) * 8 + ((jy % 33 + 3) // 4)
    for index in range(jm):
        j_day_no += 31 if index < 6 else 30
    j_day_no += jd

    g_day_no = j_day_no + 79
    gy = 1600 + 400 * (g_day_no // 146097)
    g_day_no %= 146097
    leap = True
    if g_day_no >= 36525:
        g_day_no -= 1
        gy += 100 * (g_day_no // 36524)
        g_day_no %= 36524
        if g_day_no >= 365:
            g_day_no += 1
        else:
            leap = False
    gy += 4 * (g_day_no // 1461)
    g_day_no %= 1461
    if g_day_no >= 366:
        leap = False
        g_day_no -= 1
        gy += g_day_no // 365
        g_day_no %= 365

    month_lengths = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 1
    while gm <= 12 and g_day_no >= month_lengths[gm - 1]:
        g_day_no -= month_lengths[gm - 1]
        gm += 1
    return date(gy, gm, g_day_no + 1)


def _gregorian_to_jalali(value: date) -> tuple[int, int, int]:
    gy = value.year - 1600
    gm = value.month - 1
    gd = value.day - 1
    g_day_no = 365 * gy + (gy + 3) // 4 - (gy + 99) // 100 + (gy + 399) // 400
    g_month_lengths = [31, 29 if (value.year % 4 == 0 and (value.year % 100 != 0 or value.year % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    for index in range(gm):
        g_day_no += g_month_lengths[index]
    g_day_no += gd

    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053
    j_day_no %= 12053
    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461
    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365
    if j_day_no < 186:
        jm = 1 + j_day_no // 31
        jd = 1 + j_day_no % 31
    else:
        jm = 7 + (j_day_no - 186) // 30
        jd = 1 + (j_day_no - 186) % 30
    return jy, jm, jd


def _jalali_to_iso(year: int, month: int, day: int) -> str | None:
    try:
        return _jalali_to_gregorian(year, month, day).isoformat()
    except (ValueError, OverflowError):
        return None


def _jalali_today(now: datetime | None = None) -> tuple[int, int, int]:
    local_now = now or datetime.now().astimezone()
    return _gregorian_to_jalali(local_now.date())


def parse_event_date(text: str, now: datetime | None = None) -> dict[str, str] | None:
    """Extract only a date explicitly tied to the IPO sale/order-taking.

    Dates of publication, conferences, meetings, and other events are not
    accepted merely because they occur in an IPO-related notice.
    """
    body = clean_text(text)
    today_year, today_month, _today_day = _jalali_today(now)

    numeric_pattern = re.compile(
        r"(?<!\d)(13\d{2}|14\d{2})\s*[/-]\s*(\d{1,2})\s*[/-]\s*(\d{1,2})(?!\d)"
    )
    month_pattern = "|".join(sorted((re.escape(x) for x in _MONTHS), key=len, reverse=True))
    named_pattern = re.compile(
        rf"(?<!\d)(\d{{1,2}})\s*(?:ام\s*)?(?:ماه\s*)?({month_pattern})(?:\s*ماه)?(?:\s*(13\d{{2}}|14\d{{2}}))?"
    )

    candidates: list[tuple[int, int, int, int, int, str]] = []
    for match in numeric_pattern.finditer(body):
        year, month, day = map(int, match.groups())
        candidates.append((match.start(), match.end(), year, month, day, "numeric"))
    for match in named_pattern.finditer(body):
        day = int(match.group(1))
        month = _MONTHS[match.group(2)]
        year = int(match.group(3)) if match.group(3) else today_year
        if not match.group(3) and month <= today_month - 6:
            year += 1
        candidates.append((match.start(), match.end(), year, month, day, "named"))

    # A date must be tied to a sale/order-taking phrase in its own line or
    # neighboring line. This deliberately prefers a missing date over a guess.
    lines = body.splitlines() or [body]
    offsets: list[tuple[int, int]] = []
    cursor = 0
    for line in lines:
        offsets.append((cursor, cursor + len(line)))
        cursor += len(line) + 1

    sale_anchor = re.compile(
        r"(?:تاریخ\s*(?:عرضه|سفارش\s*گیری|ثبت\s*سفارش)|"
        r"زمان\s*عرضه|روز\s*عرضه|"
        r"عرضه\s*(?:می\s*شود|خواهد\s*شد|می\s*گردد|انجام\s*می\s‌شود)|"
        r"سفارش\s*گیری\s*(?:در|از|روز)|در\s*روز\s*عرضه)",
        re.IGNORECASE,
    )
    unrelated_anchor = re.compile(
        r"کنفرانس|برگزاری|اطلاعات\s*حاصل|تاریخ\s*(?:انتشار|اطلاعیه)|"
        r"تاریخ\s*ثبت(?!\s*سفارش)|منتشر\s*(?:شد|گردید)|"
        r"جلسه|معارفه|ثبت\s*اطلاعیه",
        re.IGNORECASE,
    )

    accepted: list[tuple[int, dict[str, str]]] = []
    for start, end, year, month, day, _kind in sorted(candidates):
        line_index = next((i for i, (a, b) in enumerate(offsets) if a <= start <= b), 0)
        nearby_lines = lines[max(0, line_index - 1):min(len(lines), line_index + 2)]
        context = "\n".join(nearby_lines)
        # Exclude dates clearly describing another event, even if the notice
        # elsewhere mentions an upcoming IPO.
        date_line = lines[line_index]
        if unrelated_anchor.search(date_line):
            continue
        anchor_match = sale_anchor.search(context)
        if not anchor_match:
            continue
        # The date's own line must not describe publication/conference activity.
        # Neighboring lines may legitimately contain the general IPO title.
        iso = _jalali_to_iso(year, month, day)
        if iso:
            confidence = 3 if re.search(
                r"تاریخ\s*(?:عرضه|سفارش\s*گیری|ثبت\s*سفارش)|زمان\s*عرضه|روز\s*عرضه",
                context,
            ) else 2
            accepted.append((confidence, {
                "date_jalali": f"{year:04d}/{month:02d}/{day:02d}",
                "date_iso": iso,
                "date_confidence": str(confidence),
            }))

    if not accepted:
        return None
    # Explicitly labeled offer dates outrank dates merely near an offer sentence.
    accepted.sort(key=lambda item: item[0], reverse=True)
    best_confidence = accepted[0][0]
    best = [item[1] for item in accepted if item[0] == best_confidence]
    # If the same notice contains two equally credible, conflicting sale dates,
    # do not choose one arbitrarily.
    unique = {(item["date_jalali"], item["date_iso"]) for item in best}
    if len(unique) != 1:
        return None
    return best[0]


def _extract_symbol(text: str) -> str | None:
    # Prefer the explicitly labeled ticker. Some channels place the company
    # name as the first hashtag, followed by «نماد: #TICKER».
    labeled = re.search(
        r"نماد\s*(?:معاملاتی)?\s*[:：]?\s*#?\s*[«\"'(\[]?\s*([آ-یA-Za-z]{2,30}[0-9۰-۹]?)",
        text,
    )
    if labeled:
        return re.sub(r"[1۱]$", "", labeled.group(1))

    hashtags = re.findall(r"#\s*([\wآ-ی۰-۹٠-٩]+)", text, flags=re.UNICODE)
    for raw in hashtags:
        token = clean_text(raw).replace(" ", "")
        token_key = token.replace("‌", "_")
        if token_key in GENERIC_HASHTAGS or token in GENERIC_HASHTAGS:
            continue
        if len(token) < 2:
            continue
        token = re.sub(r"[1۱]$", "", token)
        if token and token not in GENERIC_HASHTAGS:
            return token
    return None


def _extract_company(text: str) -> str | None:
    patterns = [
        r"شرکت\s+(.{3,100}?)(?=\s+(?:به\s+روش|در\s+نماد|با\s+نماد|در\s+(?:بازار|بورس|فرابورس))|\s*\(#|[،؛\n]|$)",
        r"سهام\s+شرکت\s+(.{3,100}?)(?=\s+(?:به\s+روش|در\s+نماد|با\s+نماد|در\s+(?:بازار|بورس|فرابورس))|\s*\(#|[،؛\n]|$)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            name = match.group(1).strip(" # :،؛.\"'«»")
            name = name.replace("_", " ").replace("  ", " ").strip()
            if name and "عرضه اولیه" not in name:
                return name

    hashtag_company = re.search(
        r"(?:سهام\s+)?شرکت\s+#([\wآ-ی۰-۹]+)", text
    )
    if hashtag_company:
        return hashtag_company.group(1).replace("_", " ").strip()
    return None


def _extract_labeled_value(text: str, labels: list[str], max_len: int = 90) -> str | None:
    for label in labels:
        pattern = rf"{label}\s*[:：]?\s*([^\n؛;]+)"
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            value = match.group(1).strip(" :،؛,.\t")
            # Avoid capturing a whole paragraph after a label with no value.
            value = re.split(r"\s{2,}|\s+(?:و\s+)?(?:در\s+این\s+خصوص|برای\s+اطلاع)", value)[0]
            return value[:max_len].strip() or None
    return None


def _extract_volume(text: str) -> str | None:
    value = _extract_labeled_value(
        text,
        [
            r"تعداد\s+کل\s+سهام\s+قابل\s+عرضه",
            r"تعداد\s+سهام\s+قابل\s+عرضه",
            r"حجم\s+کل\s+عرضه",
            r"میزان\s+عرضه",
        ],
        80,
    )
    if value:
        return value

    # Typical official notice sentence: «تعداد 851,535,000 سهم ... عرضه می‌شود».
    match = re.search(r"تعداد\s+([\d,٬،.]+)\s*سهم", text)
    if match:
        before = text[max(0, match.start() - 35):match.start()]
        if not re.search(r"هر\s+کد|قابل\s+خرید|سهمیه", before):
            return f"{match.group(1)} سهم"
    return None


def _extract_quota(text: str) -> str | None:
    value = _extract_labeled_value(
        text,
        [
            r"حداکثر\s+تعداد\s+سهام\s+قابل\s+خریداری\s+هر\s+کد",
            r"حداکثر\s+تعداد\s+قابل\s+خریداری\s+هر\s+کد",
            r"حداکثر\s+سهمیه\s+هر\s+کد\s+حقیقی\s+و\s+حقوقی",
            r"حداکثر\s+سهمیه\s+هر\s+کد",
            r"حداکثر\s+میزان\s+سهمیه\s+هر\s+(?:فرد|کد)",
            r"حداکثر\s+سهمیه\s+هر\s+(?:فرد|شخص)",
            r"سهمیه\s+هر\s+کد",
        ],
        80,
    )
    if value:
        return value
    match = re.search(r"هر\s+کد[^\n]{0,35}?([\d,٬،.]+)\s*سهم", text)
    return f"{match.group(1)} سهم" if match else None


def parse_ipo_announcement(
    raw_text: str,
    *,
    market: str,
    source_name: str,
    source_url: str,
    source_kind: str,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Parse one candidate announcement. Returns None for non-IPO content."""
    text = clean_text(raw_text)
    compact = text.replace(" ", "")

    if not re.search(r"عرضه[\s_‌]*اولیه", text):
        return None

    # These are not share IPOs. Avoid debt subscriptions and fund subscriptions.
    excluded_terms = ["اوراق مرابحه", "اوراق اجاره", "پذیره نویسی اوراق", "واحدهای صندوق", "صندوق کالایی"]
    if any(term.replace(" ", "") in compact for term in excluded_terms):
        return None

    # Introductory meetings and the admission/listing process are not the offer date.
    meeting_terms = [
        "جلسه معارفه", "نشست اول", "نشست دوم", "پرسش و پاسخ", "درج نماد",
        "اطلاعات حاصل از برگزاری کنفرانس", "کنفرانس اطلاع رسانی",
        "ضرورت برگزاری کنفرانس", "اطلاعیه کنفرانس اطلاع رسانی",
    ]
    if any(term.replace(" ", "") in compact for term in meeting_terms):
        return None

    date_info = parse_event_date(text, now=now)
    symbol = _extract_symbol(text)
    if not date_info or not symbol:
        return None

    method = None
    if re.search(r"بوک[\s‌-]*بیلدینگ", text, flags=re.IGNORECASE):
        method = "ثبت سفارش (بوک‌بیلدینگ)"
    elif "ترکیبی" in text:
        method = "ترکیبی"
    elif "ثبت سفارش" in text:
        method = "ثبت سفارش"
    elif "حراج" in text:
        method = "حراج"

    price = _extract_labeled_value(
        text,
        [
            r"قیمت\s*ارزش\s*گذاری",
            r"قیمت\s*مبنا",
            r"قیمت\s*عرضه",
            r"قیمت\s*ثابت",
            r"قیمت\s*سفارش\s*گذاری",
            r"حداکثر\s*قیمت",
        ],
        100,
    )
    price_range = _extract_labeled_value(
        text,
        [r"دامنه\s*قیمت(?:ی)?", r"بازه\s*قیمتی", r"دامنه\s*قیمتی"],
        100,
    )
    max_amount = _extract_labeled_value(
        text,
        [r"حداکثر\s*مبلغ\s*مورد\s*نیاز", r"حداکثر\s*مبلغ"],
        100,
    )
    order_time = _extract_labeled_value(
        text,
        [r"ساعت\s*ثبت\s*سفارش", r"زمان\s*ثبت\s*سفارش", r"ساعت\s*عرضه"],
        80,
    )
    offer_manager = _extract_labeled_value(text, [r"مدیر\s*عرضه"], 100)
    underwriter = _extract_labeled_value(text, [r"متعهد\s*خرید"], 100)

    return {
        "market": market,
        "symbol": symbol,
        "company": _extract_company(text),
        "date_jalali": date_info["date_jalali"],
        "date_iso": date_info["date_iso"],
        "date_confidence": date_info.get("date_confidence", "1"),
        "total_shares": _extract_volume(text),
        "quota_per_code": _extract_quota(text),
        "price": price,
        "price_range": price_range,
        "max_amount": max_amount,
        "order_time": order_time,
        "offer_manager": offer_manager,
        "underwriter": underwriter,
        "method": method,
        "source_name": source_name,
        "source_kind": source_kind,
        "source_url": source_url,
    }
