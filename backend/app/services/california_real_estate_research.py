from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal
from urllib.parse import parse_qs, urlparse

import httpx

from app.core.config import settings
from app.services.assistant_llm import (
    configured_provider_name,
    fallback_provider_name,
    generate_json_response,
    model_for_provider,
    parse_json_payload,
    provider_is_configured,
)
from app.services.california_real_estate_kb import (
    CaliforniaRealEstateKbMatch,
    build_grounded_ca_real_estate_answer,
    kb_answer_requires_disclaimer,
    kb_match_needs_web_fallback,
    search_ca_real_estate_kb,
)


logger = logging.getLogger(__name__)

_DUCKDUCKGO_HTML_URL = "https://html.duckduckgo.com/html/"
_DUCKDUCKGO_LITE_URL = "https://lite.duckduckgo.com/lite/"
_SEARCH_RESULT_PATTERN = re.compile(
    r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_LITE_RESULT_PATTERN = re.compile(
    r"<a[^>]*href=\"([^\"]+)\"[^>]*class='result-link'[^>]*>(.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
_SCRIPT_STYLE_PATTERN = re.compile(r"(?is)<(script|style|noscript|svg).*?>.*?</\1>")
_TAG_PATTERN = re.compile(r"(?is)<[^>]+>")
_SPACE_PATTERN = re.compile(r"\s+")
_LEGAL_TERMS = (
    "adverse possession",
    "statute",
    "record",
    "recorded",
    "recording",
    "recordation",
    "deed",
    "title",
    "contract",
    "contingency",
    "escrow",
    "disclosure",
    "agency",
    "claim",
    "ownership",
)
_COMPLIANCE_TERMS = (
    "disclose",
    "disclosure",
    "fiduciary",
    "dual agency",
    "fair housing",
    "steering",
    "protected class",
    "trust fund",
    "can i say",
    "advertis",
    "legal advice",
    "attorney",
    "broker",
    "material fact",
    "roof leak",
    "water damage",
    "seller wants to hide",
    "schools",
    "crime",
    "neighborhood",
)
_OFFICIAL_COMPLIANCE_DOMAINS = (
    "dre.ca.gov",
    "leginfo.legislature.ca.gov",
    "courts.ca.gov",
    "hud.gov",
    "consumerfinance.gov",
)
_DOMAIN_SCORES = (
    ("leginfo.legislature.ca.gov", 30),
    ("courts.ca.gov", 28),
    ("dre.ca.gov", 26),
    (".ca.gov", 24),
    ("hud.gov", 24),
    ("consumerfinance.gov", 22),
    ("california.public.law", 10),
    ("public.law", 8),
    ("findlaw.com", 4),
    ("justia.com", 3),
    ("nolo.com", 2),
)


@dataclass(frozen=True)
class WebResearchSource:
    title: str
    url: str
    domain: str
    snippet: str
    score: float


@dataclass(frozen=True)
class CaliforniaRealEstateResearchResult:
    query: str
    answer: str
    matches: tuple[CaliforniaRealEstateKbMatch, ...]
    web_sources: tuple[WebResearchSource, ...]
    fallback_mode: Literal["kb", "hybrid", "web"]
    no_results: bool


def _normalize_text(value: str) -> str:
    lowered = value.lower()
    lowered = lowered.replace("tds", "transfer disclosure statement")
    lowered = lowered.replace("nhd", "natural hazard disclosure")
    lowered = lowered.replace("apr", "annual percentage rate")
    lowered = lowered.replace("dre", "california department of real estate")
    lowered = re.sub(r"[^a-z0-9/]+", " ", lowered)
    return _SPACE_PATTERN.sub(" ", lowered).strip()


def _tokenize(value: str) -> list[str]:
    return [token for token in _normalize_text(value).split(" ") if token]


def _query_for_search(query: str) -> str:
    normalized = query.lower()
    if "california" in normalized:
        return query
    return f"California {query}"


def _candidate_search_queries(query: str) -> list[str]:
    normalized = _normalize_text(query)
    candidates: list[str] = []
    boosters: list[str] = []

    if ("record" in normalized or "unrecorded" in normalized or "recordation" in normalized) and "deed" in normalized:
        boosters.append("unrecorded deed")
        boosters.append("effect of unrecorded deed")
    if "adverse possession" in normalized or any(term in normalized for term in ("claim the house back", "claim", "comes back", "years")):
        boosters.append("adverse possession")
    if "statute" in normalized or "years" in normalized:
        boosters.append("statute of limitations")
    if "earnest money" in normalized or ("deposit" in normalized and "back" in normalized):
        boosters.append("earnest money deposit buyer backs out")
    if "dual agency" in normalized:
        boosters.append("dual agency disclosure")
    if "tds" in normalized or "transfer disclosure" in normalized:
        boosters.append("transfer disclosure statement")
    if "nhd" in normalized or "natural hazard" in normalized:
        boosters.append("natural hazard disclosure")
    if "apr" in normalized:
        boosters.append("annual percentage rate")

    if boosters:
        candidates.append(_query_for_search(" ".join(dict.fromkeys(boosters))))

    meaningful_terms = [term for term in _tokenize(query) if len(term) >= 4]
    if meaningful_terms:
        condensed = " ".join(list(dict.fromkeys(meaningful_terms))[:8])
        if condensed:
            candidates.append(_query_for_search(condensed))

    candidates.append(_query_for_search(query))

    unique: list[str] = []
    for candidate in candidates:
        clean = candidate.strip()
        if clean and clean not in unique:
            unique.append(clean)
    return unique


def _unwrap_duckduckgo_url(url: str) -> str:
    clean = html.unescape(url)
    if clean.startswith("//"):
        clean = f"https:{clean}"
    if "uddg=" not in clean:
        return clean
    parsed = urlparse(clean)
    return parse_qs(parsed.query).get("uddg", [clean])[0]


def _domain_score(domain: str) -> int:
    normalized = domain.lower()
    for suffix, score in _DOMAIN_SCORES:
        if normalized == suffix or normalized.endswith(suffix):
            return score
    return 0


def _is_official_compliance_domain(domain: str) -> bool:
    normalized = domain.lower()
    for official_domain in _OFFICIAL_COMPLIANCE_DOMAINS:
        if normalized == official_domain or normalized.endswith(f".{official_domain}"):
            return True
    return normalized.endswith(".gov")


def _extract_visible_text(html_text: str) -> str:
    without_scripts = _SCRIPT_STYLE_PATTERN.sub(" ", html_text)
    without_tags = _TAG_PATTERN.sub(" ", without_scripts)
    plain = html.unescape(without_tags)
    return _SPACE_PATTERN.sub(" ", plain).strip()


def _best_snippet_from_text(text: str, query: str, max_length: int = 320) -> str:
    if not text:
        return ""
    lowered = text.lower()
    query_terms = [term for term in _tokenize(query) if len(term) >= 4]
    if not query_terms:
        snippet = text[:max_length]
        return snippet.rstrip(". ") + ("." if snippet else "")

    best_window = ""
    best_score = -1
    for term in query_terms[:8]:
        start = 0
        while True:
            found = lowered.find(term, start)
            if found < 0:
                break
            window_start = max(0, found - 140)
            window_end = min(len(text), found + 180)
            window = text[window_start:window_end].strip()
            window_lower = window.lower()
            score = sum(1 for item in set(query_terms) if item in window_lower)
            if score > best_score:
                best_score = score
                best_window = window
            start = found + len(term)
    snippet = best_window or text[:max_length]
    snippet = snippet.strip()
    if len(snippet) > max_length:
        snippet = snippet[: max_length - 3].rstrip() + "..."
    return snippet


def _is_compliance_sensitive_query(query: str, matches: list[CaliforniaRealEstateKbMatch]) -> bool:
    normalized = _normalize_text(query)
    if any(term in normalized for term in _COMPLIANCE_TERMS):
        return True
    if any(term in normalized for term in _LEGAL_TERMS):
        return True
    for match in matches[:3]:
        if match.entry.layer in {"law", "ethics", "compliance_risk", "scenario"}:
            return True
        if match.entry.authority_level in {"statute", "official_guidance"}:
            return True
    return False


def _filter_web_sources_for_query(
    query: str,
    matches: list[CaliforniaRealEstateKbMatch],
    sources: tuple[WebResearchSource, ...] | list[WebResearchSource],
) -> tuple[WebResearchSource, ...]:
    items = list(sources)
    if _is_compliance_sensitive_query(query, matches):
        official_items = [item for item in items if _is_official_compliance_domain(item.domain)]
        if official_items:
            items = official_items

    deduped: list[WebResearchSource] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        key = (item.domain.lower(), item.title.strip().lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    deduped.sort(key=lambda item: (-item.score, item.domain, item.title))
    return tuple(deduped)


@lru_cache(maxsize=128)
def _fetch_url_snippet(url: str, query: str) -> str:
    if url.lower().endswith(".pdf"):
        return ""
    try:
        response = httpx.get(
            url,
            timeout=12.0,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; RealEstateAgentAI/1.0)"},
        )
        response.raise_for_status()
        text = _extract_visible_text(response.text)
        return _best_snippet_from_text(text, query)
    except Exception:
        logger.debug("web research page fetch failed for url=%s", url, exc_info=True)
        return ""


@lru_cache(maxsize=128)
def search_web_for_ca_real_estate_answer(query: str, *, top_k: int = 4) -> tuple[WebResearchSource, ...]:
    seen_urls: set[str] = set()
    results: list[WebResearchSource] = []
    for search_query in _candidate_search_queries(query):
        query_terms = set(_tokenize(search_query))
        responses: list[tuple[str, str]] = []
        for endpoint, pattern_name in (
            (_DUCKDUCKGO_HTML_URL, "html"),
            (_DUCKDUCKGO_LITE_URL, "lite"),
        ):
            try:
                response = httpx.get(
                    endpoint,
                    params={"q": search_query},
                    timeout=12.0,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; RealEstateAgentAI/1.0)"},
                    follow_redirects=True,
                )
            except Exception:
                logger.warning("web search fallback failed for endpoint=%s query=%s", endpoint, search_query, exc_info=True)
                continue
            if response.status_code != 200:
                continue
            responses.append((response.text, pattern_name))

        for markup, pattern_name in responses:
            pattern = _SEARCH_RESULT_PATTERN if pattern_name == "html" else _LITE_RESULT_PATTERN
            for match in pattern.finditer(markup):
                url = _unwrap_duckduckgo_url(match.group(1))
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                title = " ".join(re.sub(r"<.*?>", " ", match.group(2)).split())
                if not title:
                    continue
                parsed = urlparse(url)
                domain = parsed.netloc.lower()
                if not domain:
                    continue
                title_terms = set(_tokenize(title))
                overlap = len(query_terms.intersection(title_terms))
                score = float(_domain_score(domain) + (overlap * 8))
                if url.lower().endswith(".pdf"):
                    score -= 4
                snippet = _fetch_url_snippet(url, search_query)
                if snippet:
                    score += min(12, sum(1 for term in query_terms if term in snippet.lower()) * 2)
                results.append(
                    WebResearchSource(
                        title=title,
                        url=url,
                        domain=domain,
                        snippet=snippet,
                        score=round(score, 3),
                    )
                )
                if len(results) >= max(top_k * 4, 10):
                    break

    results.sort(key=lambda item: (-item.score, item.domain, item.title))
    filtered = [item for item in results if item.snippet or item.domain.endswith(".gov") or "law" in item.domain]
    return tuple(filtered[:top_k])


def _web_answer_needs_disclaimer(query: str, matches: list[CaliforniaRealEstateKbMatch]) -> bool:
    normalized = query.lower()
    if kb_answer_requires_disclaimer(matches):
        return True
    return any(term in normalized for term in _LEGAL_TERMS)


def _deterministic_web_answer(
    query: str,
    matches: list[CaliforniaRealEstateKbMatch],
    web_sources: list[WebResearchSource],
) -> str:
    if not web_sources:
        answer = build_grounded_ca_real_estate_answer(query, matches)
        if _web_answer_needs_disclaimer(query, matches) and "informational, not legal advice" not in answer.lower():
            answer = f"{answer}\n\nThis is informational, not legal advice."
        return answer

    lead = web_sources[0]
    lines = [
        "I couldn't ground that confidently from the California real estate knowledge base alone, so I checked current web sources.",
    ]
    if lead.snippet:
        lines.append(lead.snippet)
    if len(web_sources) > 1 and web_sources[1].snippet:
        lines.append(f"Another relevant source notes: {web_sources[1].snippet}")
    lines.append("Web grounding:")
    for source in web_sources[:3]:
        lines.append(f"- {source.title} ({source.domain})")
    if _web_answer_needs_disclaimer(query, matches):
        lines.append("This is informational, not legal advice.")
    return "\n\n".join(lines)


def _synthesize_web_fallback_answer(
    query: str,
    matches: list[CaliforniaRealEstateKbMatch],
    web_sources: list[WebResearchSource],
) -> str | None:
    if not web_sources:
        return None
    providers = [configured_provider_name(), fallback_provider_name()]
    provider = next((item for item in providers if item != "fallback" and provider_is_configured(item)), None)
    if provider is None:
        return None
    model = model_for_provider(provider, task_type="heavy")
    kb_context = "\n".join(
        f"- KB {match.entry.topic} / {match.entry.subtopic}: {match.entry.answer}"
        for match in matches[:2]
    ) or "- No confident KB-only match."
    web_context = "\n".join(
        f"- {source.title} | {source.domain} | {source.url}\n  Snippet: {source.snippet or 'No snippet captured.'}"
        for source in web_sources[:4]
    )
    system_prompt = (
        "You are grounding a California real estate informational answer. "
        "Use only the provided knowledge-base context and web source snippets. "
        "Do not give legal advice or claim certainty on disputed property-rights issues. "
        "If the sources are incomplete, say that clearly. "
        "Return strict JSON with keys: answer."
    )
    user_prompt = (
        f"Question:\n{query}\n\n"
        f"Starter KB context:\n{kb_context}\n\n"
        f"Web source snippets:\n{web_context}\n\n"
        "Write a concise, practical answer. "
        "If the issue depends on facts like possession, taxes, a valid delivered deed, a later bona fide purchaser, or court action, say so. "
        "Add 'This is informational, not legal advice.' at the end when the topic is legal, title, contract, disclosure, or regulatory."
    )
    result = generate_json_response(
        provider=provider,
        model=model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
    )
    if result is None:
        return None
    payload = parse_json_payload(result.content)
    if not payload:
        return None
    answer = str(payload.get("answer") or "").strip()
    return answer or None


def build_california_real_estate_research_response(
    query: str,
    *,
    top_k: int = 5,
) -> CaliforniaRealEstateResearchResult:
    matches = search_ca_real_estate_kb(query, top_k=top_k)
    if not kb_match_needs_web_fallback(query, matches):
        return CaliforniaRealEstateResearchResult(
            query=query,
            answer=build_grounded_ca_real_estate_answer(query, matches),
            matches=tuple(matches),
            web_sources=tuple(),
            fallback_mode="kb",
            no_results=not matches,
        )

    web_sources = list(_filter_web_sources_for_query(query, matches, search_web_for_ca_real_estate_answer(query, top_k=8)))[:4]
    fallback_mode: Literal["hybrid", "web"] = "web" if not matches else "hybrid"
    synthesized = _synthesize_web_fallback_answer(query, matches, web_sources)
    answer = synthesized or _deterministic_web_answer(query, matches, web_sources)
    if _web_answer_needs_disclaimer(query, matches) and "informational, not legal advice" not in answer.lower():
        answer = f"{answer}\n\nThis is informational, not legal advice."
    return CaliforniaRealEstateResearchResult(
        query=query,
        answer=answer,
        matches=tuple(matches),
        web_sources=tuple(web_sources),
        fallback_mode=fallback_mode,
        no_results=not matches and not web_sources,
    )


def serialize_web_research_source(source: WebResearchSource) -> dict[str, Any]:
    return {
        "title": source.title,
        "url": source.url,
        "domain": source.domain,
        "snippet": source.snippet,
        "score": source.score,
    }
