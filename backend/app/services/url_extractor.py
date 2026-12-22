"""SSRF-safe URL, X/Tweet, and Polymarket content extractor.

Security invariants:
- Only allows http:// and https:// schemes; rejects credentials, control chars,
  empty hostnames, and URLs longer than 2048 chars.
- Blocks localhost, cloud metadata endpoints (169.254.169.254, metadata.google.internal),
  and any IP address that is private, loopback, link-local, multicast, reserved,
  unspecified, or non-global (both IPv4 and IPv6, including IPv4-mapped IPv6).
- Validates DNS resolution via socket.getaddrinfo on the initial URL AND on
  every manual redirect hop (allow_redirects=False, max 4 hops).
- Caps response streaming at 1.5 MB and enforces a 10-second timeout per request.
- Caps extracted text at 15,000 characters.
"""

from __future__ import annotations

import html
import ipaddress
import json
import math
from datetime import datetime, timezone
import re
import socket
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urljoin, urlparse

import requests

MAX_URL_LENGTH = 2048
MAX_REDIRECTS = 4
MAX_DOWNLOAD_BYTES = int(1.5 * 1024 * 1024)  # 1.5 MB
MAX_TEXT_CHARS = 15_000
REQUEST_TIMEOUT = 10

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)

_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata.goog",
    "metadata",
    "instance-data",
}

_X_HOSTS = {
    "x.com",
    "www.x.com",
    "mobile.x.com",
    "twitter.com",
    "www.twitter.com",
    "mobile.twitter.com",
    "m.twitter.com",
}

_X_STATUS_RE = re.compile(r"/status(?:es)?/(\d+)", re.I)
_POLYMARKET_HOSTS = {"polymarket.com", "www.polymarket.com"}
_POLYMARKET_EVENT_RE = re.compile(r"^/event/([^/?#]+)", re.I)
_CHARSET_RE = re.compile(r"charset\s*=\s*['\"]?([A-Za-z0-9._-]+)", re.I)


def _check_ip_allowed(ip_str: str) -> None:
    """Raise ValueError if an IP string is non-public or unsafe."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError as exc:
        raise ValueError(f"Invalid IP address: {ip_str}") from exc

    candidates = [ip]
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        candidates.append(ip.ipv4_mapped)

    for addr in candidates:
        if (
            addr.is_private
            or addr.is_loopback
            or addr.is_link_local
            or addr.is_multicast
            or addr.is_reserved
            or addr.is_unspecified
            or not addr.is_global
        ):
            raise ValueError(f"Blocked non-public IP address: {ip_str}")


def _validate_and_resolve_url(url: str) -> str:
    """Validate URL syntax, scheme, hostname, and DNS resolution against SSRF.

    Raises:
        ValueError: if URL is malformed, uses a disallowed scheme, or resolves
                    to a blocked/private/loopback/link-local/reserved IP.
        RuntimeError: if DNS resolution fails for an otherwise valid hostname.
    """
    if not isinstance(url, str):
        raise ValueError("URL must be a string")
    cleaned = url.strip()
    if not cleaned:
        raise ValueError("URL is required")
    if len(cleaned) > MAX_URL_LENGTH:
        raise ValueError(f"URL exceeds maximum length of {MAX_URL_LENGTH} characters")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ValueError("URL contains invalid control characters")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise ValueError("Only http and https URLs are allowed")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URLs with embedded credentials are not allowed")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("URL must include a valid hostname")
    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".localhost") or hostname.endswith(".local"):
        raise ValueError(f"Blocked hostname: {hostname}")

    # Direct IP literal check before DNS lookup
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        is_ip_literal = False
    else:
        is_ip_literal = True

    if is_ip_literal:
        _check_ip_allowed(hostname)
        return cleaned

    port = parsed.port or (443 if scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise RuntimeError(f"Could not resolve host '{hostname}': {exc}") from exc
    except OSError as exc:
        raise RuntimeError(f"DNS lookup error for '{hostname}': {exc}") from exc

    if not infos:
        raise RuntimeError(f"No DNS records found for '{hostname}'")

    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = str(sockaddr[0]).split("%", 1)[0]
        _check_ip_allowed(ip_str)

    return cleaned


def _safe_fetch(
    url: str,
    *,
    accept: str = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
) -> Tuple[str, bytes, str]:
    """Fetch a URL with strict SSRF validation on every redirect hop.

    Returns:
        (final_url, body_bytes, content_type)
    Raises:
        ValueError: if initial URL or any redirect target fails SSRF validation.
        RuntimeError: on network timeout, connection error, or non-2xx HTTP status.
    """
    current_url = _validate_and_resolve_url(url)
    headers = {
        "User-Agent": _USER_AGENT,
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
    }

    for hop in range(MAX_REDIRECTS + 1):
        try:
            resp = requests.get(
                current_url,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
                stream=True,
            )
        except requests.Timeout as exc:
            raise RuntimeError(f"Request timed out after {REQUEST_TIMEOUT}s") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"Failed to fetch URL: {exc}") from exc

        try:
            status = resp.status_code
            if status in (301, 302, 303, 307, 308):
                location = (resp.headers.get("Location") or "").strip()
                if not location:
                    raise RuntimeError(f"Redirect response ({status}) missing Location header")
                if hop >= MAX_REDIRECTS:
                    raise RuntimeError(f"Too many redirects (max {MAX_REDIRECTS})")
                next_url = urljoin(current_url, location)
                current_url = _validate_and_resolve_url(next_url)
                continue

            if status >= 400:
                raise RuntimeError(f"Remote server returned HTTP {status}")

            chunks: List[bytes] = []
            total = 0
            for chunk in resp.iter_content(chunk_size=16384):
                if not chunk:
                    continue
                remaining = MAX_DOWNLOAD_BYTES - total
                if remaining <= 0:
                    break
                if len(chunk) > remaining:
                    chunks.append(chunk[:remaining])
                    total += remaining
                    break
                chunks.append(chunk)
                total += len(chunk)

            content_type = resp.headers.get("Content-Type") or ""
            return current_url, b"".join(chunks), content_type
        finally:
            resp.close()

    raise RuntimeError(f"Too many redirects (max {MAX_REDIRECTS})")


def _decode_bytes(raw: bytes, content_type: str = "") -> str:
    """Decode downloaded bytes using HTTP header charset, HTML meta charset, or UTF-8."""
    if not raw:
        return ""

    m = _CHARSET_RE.search(content_type or "")
    if m:
        enc = m.group(1).strip()
        try:
            return raw.decode(enc, errors="replace")
        except LookupError:
            pass

    head = raw[:4096].decode("ascii", errors="ignore")
    m_meta = _CHARSET_RE.search(head)
    if m_meta:
        enc = m_meta.group(1).strip()
        try:
            return raw.decode(enc, errors="replace")
        except LookupError:
            pass

    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass

    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None:
            return str(best)
    except Exception:
        pass

    return raw.decode("utf-8", errors="replace")


def _collapse_ws(text: str) -> str:
    """Collapse excessive whitespace while preserving clean paragraph breaks."""
    if not text:
        return ""
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.splitlines()]
    out: List[str] = []
    prev_blank = False
    for ln in lines:
        if not ln:
            if out and not prev_blank:
                out.append("")
                prev_blank = True
        else:
            out.append(ln)
            prev_blank = False
    return "\n".join(out).strip()


def _strip_html_tags(snippet: str) -> str:
    """Strip HTML tags cleanly from a short HTML fragment (e.g. Twitter oEmbed)."""
    text = re.sub(r"<br\s*/?>", "\n", snippet or "", flags=re.I)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return _collapse_ws(text)


class _ArticleHTMLParser(HTMLParser):
    """Lightweight stdlib HTML text & metadata extractor."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer"}
    _BLOCK_TAGS = {
        "p", "div", "section", "article", "main", "header", "aside",
        "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "br", "blockquote", "pre",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: List[str] = []
        self.og_title: str = ""
        self.description: str = ""
        self.og_description: str = ""
        self.body_parts: List[str] = []
        self.main_parts: List[str] = []

        self._in_title = False
        self._skip_depth = 0
        self._main_depth = 0

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t == "title":
            self._in_title = True
            return
        if t == "meta":
            attr_map = {str(k).lower(): (v or "") for k, v in attrs if k}
            name = attr_map.get("name", "").strip().lower()
            prop = attr_map.get("property", "").strip().lower()
            content = attr_map.get("content", "").strip()
            if content:
                if prop == "og:title" and not self.og_title:
                    self.og_title = content
                elif prop == "og:description" and not self.og_description:
                    self.og_description = content
                elif name == "description" and not self.description:
                    self.description = content
            return
        if t in ("article", "main"):
            self._main_depth += 1
        if t in self._BLOCK_TAGS:
            self.body_parts.append("\n")
            if self._main_depth > 0:
                self.main_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        if t == "title":
            self._in_title = False
            return
        if t in self._BLOCK_TAGS:
            self.body_parts.append("\n")
            if self._main_depth > 0:
                self.main_parts.append("\n")
        if t in ("article", "main") and self._main_depth > 0:
            self._main_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0 or not data:
            return
        if self._in_title:
            self.title_parts.append(data)
            return
        self.body_parts.append(data)
        if self._main_depth > 0:
            self.main_parts.append(data)


def _extract_from_html(final_url: str, raw_bytes: bytes, content_type: str) -> Dict[str, Any]:
    ct_lower = (content_type or "").lower()
    decoded = _decode_bytes(raw_bytes, content_type)

    # Plain text or JSON document
    if "text/plain" in ct_lower or "application/json" in ct_lower:
        text = _collapse_ws(decoded)[:MAX_TEXT_CHARS]
        title = urlparse(final_url).hostname or final_url
        return {
            "url": final_url,
            "title": title[:200],
            "text": text,
            "source_type": "web",
            "length": len(text),
        }

    parser = _ArticleHTMLParser()
    parser.feed(decoded)
    parser.close()

    raw_title = _collapse_ws("".join(parser.title_parts))
    title = (parser.og_title or raw_title or urlparse(final_url).hostname or "").strip()[:240]
    desc = (parser.og_description or parser.description or "").strip()

    main_text = _collapse_ws("".join(parser.main_parts))
    body_text = _collapse_ws("".join(parser.body_parts))
    chosen_body = main_text if len(main_text) >= 120 else body_text

    sections: List[str] = []
    if title:
        sections.append(title)
    if desc and desc.lower() not in chosen_body[:400].lower():
        sections.append(desc)
    if chosen_body:
        sections.append(chosen_body)

    extracted = "\n\n".join(s for s in sections if s).strip()[:MAX_TEXT_CHARS]
    return {
        "url": final_url,
        "title": title,
        "text": extracted,
        "source_type": "web",
        "length": len(extracted),
    }


def _extract_x_tweet(url: str) -> Dict[str, Any]:
    oembed_url = f"https://publish.twitter.com/oembed?omit_script=true&url={quote(url, safe='')}"
    _, raw_bytes, content_type = _safe_fetch(oembed_url, accept="application/json")
    try:
        payload = json.loads(_decode_bytes(raw_bytes, content_type))
    except ValueError as exc:
        raise RuntimeError("Invalid JSON returned by X oEmbed endpoint") from exc

    author = str(payload.get("author_name") or "").strip()
    author_url = str(payload.get("author_url") or "").strip()
    handle = ""
    if author_url:
        tail = urlparse(author_url).path.strip("/").split("/")[0]
        if tail:
            handle = f"@{tail}"

    tweet_text = _strip_html_tags(str(payload.get("html") or ""))
    if not tweet_text:
        raise RuntimeError("X oEmbed response contained no tweet text")

    header_parts = [p for p in (author, handle) if p]
    title = f"Post by {' '.join(header_parts)}" if header_parts else "X Post"
    full_text = f"{title}\n\n{tweet_text}" if header_parts else tweet_text
    full_text = full_text.strip()[:MAX_TEXT_CHARS]

    return {
        "url": str(payload.get("url") or url),
        "title": title[:240],
        "text": full_text,
        "source_type": "x",
        "length": len(full_text),
    }


def _parse_json_list(val: Any) -> List[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
    return []


def _format_money(val: Any) -> str:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return ""
    if num >= 1_000_000:
        return f"${num / 1_000_000:.2f}M"
    if num >= 1_000:
        return f"${num / 1_000:.1f}K"
    if num > 0:
        return f"${num:.0f}"
    return ""


def _market_quotes(market):
    labels = _parse_json_list(market.get("outcomes"))
    prices = _parse_json_list(market.get("outcomePrices"))
    if not 2 <= len(labels) == len(prices) <= 100:
        return []
    if any(not isinstance(v, str) or not v.strip() or len(v) > 180 for v in labels):
        return []
    if len({v.strip().casefold() for v in labels}) != len(labels):
        return []
    tokens = _parse_json_list(market.get("clobTokenIds"))
    if market.get("clobTokenIds") is not None and (
            len(tokens) != len(labels) or any(not isinstance(v, str) or not v.strip() for v in tokens)
            or len(set(v.strip() for v in tokens)) != len(tokens)):
        return []
    quotes = []
    for i, (name, price) in enumerate(zip(labels, prices)):
        try:
            value = float(price)
        except (ValueError, TypeError, OverflowError):
            return []
        if isinstance(price, bool) or not math.isfinite(value) or not 0 <= value <= 1:
            return []
        quotes.append(dict(label=name.strip(), price=value, token=tokens[i] if tokens else None))
    return quotes


def _extract_polymarket(url: str, slug: str) -> Optional[Dict[str, Any]]:
    gamma_url = f"https://gamma-api.polymarket.com/events?slug={quote(slug, safe='')}"
    _, raw_bytes, content_type = _safe_fetch(gamma_url, accept="application/json")
    try:
        payload = json.loads(_decode_bytes(raw_bytes, content_type))
    except ValueError:
        return None

    events = payload if isinstance(payload, list) else ([payload] if isinstance(payload, dict) else [])
    matches = [e for e in events if isinstance(e, dict) and e.get("slug") == slug]
    if len(matches) != 1:
        return None
    ev = matches[0]
    market_context = []
    title = str(ev.get("title") or slug.replace("-", " ").title()).strip()
    description = _collapse_ws(str(ev.get("description") or ""))
    vol_str = _format_money(ev.get("volume") or ev.get("volumeNum"))
    end_date = str(ev.get("endDate") or ev.get("endDateIso") or "").strip()[:32]

    lines: List[str] = [f"Polymarket Event: {title}"]
    meta_bits: List[str] = []
    if vol_str:
        meta_bits.append(f"Total Volume: {vol_str}")
    if end_date:
        meta_bits.append(f"End Date: {end_date}")
    if meta_bits:
        lines.append(" | ".join(meta_bits))

    markets = ev.get("markets")
    if isinstance(markets, list) and markets:
        lines.append("\nMarket context only. Quotes are not outcomes and exact quote times are unverified.")
        for m in markets[:12]:
            if not isinstance(m, dict):
                continue
            q = str(m.get("question") or m.get("groupItemTitle") or title).strip()
            quotes = _market_quotes(m)
            odds_parts = [f"{item['label']}: {item['price'] * 100:.1f}%" for item in quotes]
            details = {k: str(m.get(k) or "")[:240] for k in
                       ("conditionId", "id", "slug", "resolutionSource", "endDate", "updatedAt", "liquidity")}
            market_context.append(dict(details, question=q[:300], rules=str(m.get("description") or "")[:1200],
                                       closed=m.get("closed") is True, quotes=quotes, role="context"))
            m_vol = _format_money(m.get("volume") or m.get("volumeNum"))
            m_end = str(m.get("endDate") or m.get("endDateIso") or "").strip()[:20]
            line = f"- {q}"
            if odds_parts:
                line += f" — {', '.join(odds_parts)}"
            else:
                line += " — unavailable (invalid or incomplete quotes)"
            if m.get("closed"):
                line += " [closed]"
            extras = [x for x in (f"Vol {m_vol}" if m_vol else "", f"Ends {m_end}" if m_end else "") if x]
            if extras:
                line += f" ({', '.join(extras)})"
            lines.append(line)

        if len(markets) > 12:
            lines.append("Partial list. Additional markets were omitted.")
    if description:
        lines.append(f"\nEvent context (check individual market rules separately):\n{description}")

    text = "\n".join(lines).strip()[:MAX_TEXT_CHARS]
    if not text:
        return None

    return {
        "url": url,
        "title": title[:240],
        "text": text,
        "source_type": "polymarket",
        "market_context": market_context,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "markets_truncated": isinstance(markets, list) and len(markets) > 12,
        "length": len(text),
    }


def extract_url_content(url: str) -> Dict[str, Any]:
    """Extract clean text & metadata from a public URL, X/Twitter post, or Polymarket event.

    Raises:
        ValueError: for invalid or SSRF-blocked URLs (caller should return HTTP 400).
        RuntimeError: for unreachable, timed-out, or failing upstream fetches (HTTP 502).
    """
    validated_url = _validate_and_resolve_url(url)
    parsed = urlparse(validated_url)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    path = parsed.path or ""

    # 1. X / Twitter status URLs via official oEmbed
    if host in _X_HOSTS and _X_STATUS_RE.search(path):
        return _extract_x_tweet(validated_url)

    # 2. Polymarket event URLs via public Gamma API (with HTML fallback)
    if host in _POLYMARKET_HOSTS:
        m_poly = _POLYMARKET_EVENT_RE.match(path)
        if m_poly:
            slug = m_poly.group(1).strip()
            if slug:
                try:
                    poly_res = _extract_polymarket(validated_url, slug)
                    if poly_res is not None:
                        return poly_res
                except ValueError:
                    raise
                except RuntimeError:
                    # Fall back to standard HTML extraction below
                    pass

    # 3. General web page extraction
    final_url, raw_bytes, content_type = _safe_fetch(validated_url)
    return _extract_from_html(final_url, raw_bytes, content_type)
