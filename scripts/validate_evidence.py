#!/usr/bin/env python3
"""Offline structural validator for a compact evidence trace.

The trace is a JSON object with `decisions` and `sources` lists. Complete traces
must contain at least one material decision, at least one decision backed by an
inspected (`opened`, `visual`, or `local`) evidence source, explicit basis for
each decision, and a check with a status and observed result for every
decision. Honest limited answers are accepted only when the trace declares
`"status": "limited"` with non-empty `limitations`; they are reported as
`limited`, never as `verified`. Vacuous, candidate-only, or assumption-only
traces fail closed as `insufficient`.

It validates trace structure and source hygiene only. It cannot verify that a
source is real, that it was actually opened or viewed, that it supports the
decision, or that a check result is truthful; those remain instructed model
behavior. It makes no network calls, reads only the explicit trace and artifact arguments,
does not read environment variables or private files, and outputs only opaque
positional references, counts, status, and issue codes (never raw IDs, raw
field values, decision prose, or raw prompts).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

MAX_TRACE_BYTES = 1024 * 1024
ALLOWED_BASIS = {"evidence", "preference", "assumption", "permission"}
INSPECTED = {"opened", "visual", "local"}
ROLES = {"evidence", "candidate"}
CHECK_STATUSES = {"passed", "failed", "blocked", "not_run", "partial", "not_applicable"}
INPUT_STATUSES = {"complete", "verified", "limited"}


class TraceInputError(Exception):
    """User-facing input error (no source prose or raw values included)."""


def _text(value: Any) -> Optional[str]:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped:
            return stripped
    return None


def _normalize_url(value: str) -> str:
    raw = value.strip()
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        return raw.rstrip("/").lower()
    if not parts.scheme or not parts.hostname:
        return raw.rstrip("/").lower()
    scheme = parts.scheme.lower()
    host = parts.hostname.lower()
    if host.startswith("www."):
        host = host[4:]
    default_port = (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    netloc = host
    if port is not None and not default_port:
        netloc = "%s:%d" % (host, port)
    path = parts.path or "/"
    if path != "/":
        path = path.rstrip("/")
    query = urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))
    return urlunsplit((scheme, netloc, path, query, ""))


def _normalize_origin(value: str) -> str:
    raw = value.strip()
    lowered = raw.lower()
    if "://" in lowered:
        return _normalize_url(lowered)
    if lowered.startswith("www."):
        lowered = lowered[4:]
    return lowered.rstrip("/")


def _has_limitations(data: Dict[str, Any]) -> bool:
    limitations = data.get("limitations")
    if isinstance(limitations, str):
        return bool(limitations.strip())
    if isinstance(limitations, list):
        return any(isinstance(item, str) and item.strip() for item in limitations)
    return False


def validate_trace(data: Any) -> Dict[str, Any]:
    issues: List[Dict[str, Any]] = []
    empty_counts = {
        "decisions": 0,
        "sources": 0,
        "evidence_sources": 0,
        "candidate_sources": 0,
        "inspected_evidence_sources": 0,
        "inspected_evidence_linked_to_decision": 0,
    }
    if not isinstance(data, dict):
        return {
            "ok": False,
            "status": "insufficient",
            "issue_count": 1,
            "counts": empty_counts,
            "issues": [{"code": "invalid_trace"}],
        }

    raw_status = _text(data.get("status"))
    input_status = (raw_status or "complete").lower()
    if input_status not in INPUT_STATUSES:
        issues.append({"code": "invalid_status"})
    mode = "limited" if input_status == "limited" else "complete"
    if mode == "limited" and not _has_limitations(data):
        issues.append({"code": "missing_limitations"})

    decisions = data.get("decisions")
    sources = data.get("sources")
    if not isinstance(decisions, list):
        issues.append({"code": "invalid_decisions"})
        decisions = []
    if not isinstance(sources, list):
        issues.append({"code": "invalid_sources"})
        sources = []

    sources_by_id: Dict[str, Dict[str, str]] = {}
    url_seen: Dict[str, str] = {}
    origin_seen: Dict[str, str] = {}
    ref_seen: Dict[str, str] = {}
    evidence_sources = 0
    candidate_sources = 0
    inspected_evidence_sources = 0

    for index, source in enumerate(sources):
        source_ref = "source[%d]" % (index + 1)
        if not isinstance(source, dict):
            issues.append({"code": "invalid_source", "source": source_ref})
            continue
        sid = _text(source.get("id"))
        if not sid:
            issues.append({"code": "missing_source_id", "source": source_ref})
            continue
        if sid in sources_by_id:
            issues.append(
                {
                    "code": "duplicate_source_id",
                    "source": source_ref,
                    "duplicate_of": sources_by_id[sid]["ref"],
                }
            )
            continue
        role = (_text(source.get("role")) or "evidence").lower()
        if role not in ROLES:
            issues.append({"code": "invalid_source_role", "source": source_ref})
            role = "evidence"
        inspection = (_text(source.get("inspection")) or "").lower()

        url_key = _normalize_url(_text(source.get("url"))) if _text(source.get("url")) else None
        origin_text = _text(source.get("origin"))
        origin_key = _normalize_origin(origin_text) if origin_text else None
        fallback_text = (
            _text(source.get("ref"))
            or _text(source.get("path"))
            or _text(source.get("title"))
        )
        fallback_key = fallback_text.casefold() if fallback_text else None
        if not url_key and not origin_key and not fallback_key:
            issues.append({"code": "missing_source_identity", "source": source_ref})

        duplicate_added = False
        if url_key:
            if url_key in url_seen:
                issues.append(
                    {
                        "code": "duplicate_source",
                        "source": source_ref,
                        "duplicate_of": url_seen[url_key],
                        "match": "canonical_url",
                    }
                )
                duplicate_added = True
            else:
                url_seen[url_key] = source_ref
        if origin_key:
            if origin_key in origin_seen:
                if not duplicate_added:
                    issues.append(
                        {
                            "code": "duplicate_source",
                            "source": source_ref,
                            "duplicate_of": origin_seen[origin_key],
                            "match": "origin",
                        }
                    )
                    duplicate_added = True
            else:
                origin_seen[origin_key] = source_ref
        if not url_key and not origin_key and fallback_key:
            if fallback_key in ref_seen:
                if not duplicate_added:
                    issues.append(
                        {
                            "code": "duplicate_source",
                            "source": source_ref,
                            "duplicate_of": ref_seen[fallback_key],
                            "match": "ref",
                        }
                    )
            else:
                ref_seen[fallback_key] = source_ref

        if role == "candidate":
            candidate_sources += 1
        else:
            evidence_sources += 1
            if inspection in INSPECTED:
                inspected_evidence_sources += 1
            else:
                issues.append(
                    {
                        "code": "uninspected_source",
                        "source": source_ref,
                        "inspection_state": "missing" if not inspection else "not_accepted",
                    }
                )
        sources_by_id[sid] = {"ref": source_ref, "role": role, "inspection": inspection}

    used_source_ids = set()
    material_decisions = 0
    inspected_evidence_linked = 0
    decision_ids = set()
    if not decisions:
        issues.append({"code": "missing_decisions"})

    for index, decision in enumerate(decisions):
        decision_ref = "decision[%d]" % (index + 1)
        if not isinstance(decision, dict):
            issues.append({"code": "invalid_decision", "decision": decision_ref})
            continue
        did = _text(decision.get("id"))
        if did is not None:
            if did in decision_ids:
                issues.append({"code": "duplicate_decision_id", "decision": decision_ref})
            decision_ids.add(did)
        prose = _text(decision.get("decision"))
        if not prose:
            issues.append({"code": "missing_decision", "decision": decision_ref})
        else:
            material_decisions += 1

        basis_text = _text(decision.get("basis"))
        basis = (basis_text or "").lower()
        if not basis_text:
            issues.append({"code": "missing_basis", "decision": decision_ref})
        elif basis not in ALLOWED_BASIS:
            issues.append({"code": "invalid_basis", "decision": decision_ref})

        evidence = decision.get("evidence", [])
        if evidence is None:
            evidence = []
        if not isinstance(evidence, list) or any(
            not isinstance(item, str) or not item.strip() for item in evidence
        ):
            issues.append({"code": "invalid_evidence_list", "decision": decision_ref})
            evidence = []
        evidence_ids = [item.strip() for item in evidence if isinstance(item, str) and item.strip()]
        if basis == "evidence" and not evidence_ids:
            issues.append({"code": "missing_evidence", "decision": decision_ref})

        check = _text(decision.get("check"))
        if not check:
            issues.append({"code": "missing_check", "decision": decision_ref})
        check_status_text = _text(decision.get("check_status"))
        check_status = (check_status_text or "").lower()
        if not check_status_text:
            issues.append({"code": "missing_check_status", "decision": decision_ref})
        elif check_status not in CHECK_STATUSES:
            issues.append({"code": "invalid_check_status", "decision": decision_ref})
        result = _text(decision.get("result"))
        if not result:
            issues.append({"code": "missing_check_result", "decision": decision_ref})

        if mode == "complete" and check_status in CHECK_STATUSES:
            if check_status not in {"passed", "not_applicable"} or (
                basis == "evidence" and check_status != "passed"
            ):
                issues.append({"code": "unresolved_check", "decision": decision_ref})

        for evidence_index, sid in enumerate(evidence_ids, start=1):
            used_source_ids.add(sid)
            info = sources_by_id.get(sid)
            if info is None:
                issues.append(
                    {
                        "code": "missing_source",
                        "decision": decision_ref,
                        "evidence_index": evidence_index,
                    }
                )
                continue
            if info["role"] == "candidate":
                issues.append(
                    {
                        "code": "uninspected_source",
                        "decision": decision_ref,
                        "source": info["ref"],
                        "inspection_state": "candidate",
                    }
                )
                continue
            if info["inspection"] in INSPECTED:
                if basis == "evidence":
                    inspected_evidence_linked += 1
            elif not any(
                issue.get("code") == "uninspected_source" and issue.get("source") == info["ref"]
                for issue in issues
            ):
                issues.append(
                    {
                        "code": "uninspected_source",
                        "decision": decision_ref,
                        "source": info["ref"],
                        "inspection_state": "missing" if not info["inspection"] else "not_accepted",
                    }
                )

    if material_decisions == 0:
        issues.append({"code": "missing_material_decision"})
    if mode == "complete" and inspected_evidence_linked == 0:
        issues.append({"code": "insufficient_evidence"})

    for sid, info in sources_by_id.items():
        if info["role"] == "evidence" and sid not in used_source_ids:
            issues.append({"code": "unused_source", "source": info["ref"]})

    issues.extend(_coverage_issues(data, sources_by_id))
    issues.sort(
        key=lambda item: (
            item.get("code", ""),
            str(item.get("decision", "")),
            str(item.get("source", "")),
            str(item.get("evidence_index", "")),
            str(item.get("source_index", "")),
        )
    )
    ok = len(issues) == 0
    output_status = "insufficient"
    if ok:
        output_status = "limited" if mode == "limited" else "verified"
    return {
        "ok": ok,
        "status": output_status,
        "issue_count": len(issues),
        "counts": {
            "decisions": len(decisions),
            "sources": len(sources),
            "evidence_sources": evidence_sources,
            "candidate_sources": candidate_sources,
            "inspected_evidence_sources": inspected_evidence_sources,
            "inspected_evidence_linked_to_decision": inspected_evidence_linked,
        },
        "issues": issues,
    }


MAX_ARTIFACT_BYTES = 1024 * 1024
MAX_ITEM_TERMS = 20
REQUIRED_ITEM_STATUSES = {"present", "unknown", "unknown_if_mentioned"}
CONFLICT_STATUSES = {"disclosed", "resolved", "unresolved"}
NEGATIVE_CLAIM_STATUSES = {"sourced", "unknown", "unknown_if_mentioned"}
_UNKNOWN_RE = re.compile(
    r"unknown|unconfirmed|unverified|unclear|unavailable|unassigned"
    r"|not (?:stated|specified|provided|given|known|established|confirmed|shown|in the sources|available|determined|decided|selected|finalized|settled)"
    r"|not (?:yet )?(?:been )?(?:approved|guaranteed|confirmed|decided|determined|selected|finalized|set|assigned|booked|scheduled)"
    r"|(?:did|does|has|have|had) not (?:yet )?(?:approve|confirm|set|state|specify|provide|decide|guarantee|select|determine|establish)"
    r"|(?:sources?|files?|notes?|notice|ledger|documents?|records?) (?:do|does) not (?:say|state|show|list|mention|give|include|specify|establish)"
    r"|\bno (?:evidence|information|mention|indication|confirmation)\b"
    r"|could not (?:confirm|verify|establish)|cannot (?:confirm|verify|establish)"
    r"|(?:still )?pending|to be (?:confirmed|determined|decided|finalized|arranged)",
    re.IGNORECASE,
)
_OVERREACH_EXIST_RE = re.compile(
    r"\bno\s+(?:approved\s+)?[a-z][a-z0-9 -]{0,35}\s+(?:applies|exists?|covers?|is on file|are on file)\b"
    r"|\b(?:does|do) not exist\b",
    re.IGNORECASE,
)
_OVERREACH_ABSENCE_RE = re.compile(
    r"\b(?:there (?:is|are) no|has no|have no)\s+"
    r"(?!(?:evidence|information|record|mention|indication|source|data|confirmation|approval|approved|confirmed|stated|specified|established|known|selected|guaranteed|figure|amount|total|detail)\b)"
    r"[a-z][a-z0-9 -]{0,40}\b",
    re.IGNORECASE,
)
_CONFLICT_RE = re.compile(
    r"conflict|disagree|differ|inconsisten|mismatch|contradict|discrepan|however|whereas|versus|\bvs\b"
    r"|do not match|does not match",
    re.IGNORECASE,
)
_RESOLUTION_RE = re.compile(
    r"supersed|replac|updated|latest|current|because|according to|per the|based on|instead",
    re.IGNORECASE,
)
_INTERNAL_NOTE_PATTERNS = (
    ("source_id_marker", re.compile(r"\[(?:S|C|D|E|R)\d+\]|\b(?:source|decision|evidence|candidate)\[\d+\]")),
    ("placeholder", re.compile(r"\b(?:TODO|TBD|FIXME|XXX)\b|\[(?:insert|placeholder)[^\]]*\]|\{\{[^}]*\}\}|<!--[\s\S]*?-->", re.IGNORECASE)),
    ("process_note", re.compile(
        r"\b(?:rubric|scorer|blind review|internal note|reviewer note|evidence map|evidence trace|private brief|bla-bla-bla|self[- ]check|final artifact check|evidence-to-decision|pre-delivery check|internal only)\b"
        r"|\[Workflow:\s*[^\]]+\]|editor[’']?s note|\(not for [a-z ]+\)",
        re.IGNORECASE,
    )),
)
_INLINE_MD_RE = re.compile(r"\*\*|__|(?<!`)`(?!`)")
_NUMERIC_TERM_RE = re.compile(r"^([$€£])?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?$")
_TIME_TERM_RE = re.compile(r"^\d{1,2}:\d{2}$")
_TABLE_SEP_RE = re.compile(r"^[\s|:-]+$")


def _terms_for(entry: Dict[str, Any]) -> Optional[List[str]]:
    raw = entry.get("terms")
    if not isinstance(raw, list) or not raw or len(raw) > MAX_ITEM_TERMS:
        return None
    terms: List[str] = []
    for term in raw:
        cleaned = _text(term)
        if cleaned is None:
            return None
        terms.append(cleaned)
    return terms


def _evidence_is_inspected(evidence: Any, sources_by_id: Dict[str, Dict[str, str]]) -> bool:
    if not isinstance(evidence, list) or not evidence:
        return False
    for sid in evidence:
        info = sources_by_id.get(_text(sid) or "")
        if info is None or info["role"] != "evidence" or info["inspection"] not in INSPECTED:
            return False
    return True


def _coverage_issues(data: Dict[str, Any], sources_by_id: Dict[str, Dict[str, str]]) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    groups = (
        ("required_items", "required_item", REQUIRED_ITEM_STATUSES),
        ("conflicts", "conflict", CONFLICT_STATUSES),
        ("negative_claims", "negative_claim", NEGATIVE_CLAIM_STATUSES),
    )
    for key, label, statuses in groups:
        if key not in data:
            continue
        entries = data[key]
        if not isinstance(entries, list):
            issues.append({"code": "invalid_" + key})
            continue
        for index, entry in enumerate(entries, start=1):
            ref = "%s[%d]" % (label, index)
            if not isinstance(entry, dict) or _terms_for(entry) is None:
                issues.append({"code": "invalid_" + label, "item": ref})
                continue
            status = (_text(entry.get("status")) or "").lower()
            if status not in statuses:
                issues.append({"code": "invalid_" + label, "item": ref})
                continue
            needs_evidence = key == "conflicts" or status == "present" or (key == "negative_claims" and status == "sourced")
            if needs_evidence and not _evidence_is_inspected(entry.get("evidence"), sources_by_id):
                issues.append({"code": label + "_without_inspected_evidence", "item": ref})
    return issues


def _normalize_match_text(value: str) -> str:
    cleaned = _INLINE_MD_RE.sub("", value)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def _term_pattern(term: str) -> re.Pattern[str]:
    norm = _normalize_match_text(term)
    num = _NUMERIC_TERM_RE.match(norm)
    if num:
        currency, digits, frac = num.groups()
        plain = digits.replace(",", "")
        if len(plain) > 3:
            groups = []
            rem = plain
            while len(rem) > 3:
                groups.append(rem[-3:])
                rem = rem[:-3]
            groups.append(rem)
            int_pat = ",?".join(reversed(groups))
        else:
            int_pat = re.escape(plain)
        cur_pat = re.escape(currency) if currency else ""
        if frac is None or set(frac) == {"0"}:
            frac_pat = r"(?:\.0+)?"
            right_bound = r"(?!\d|:\d\d|\.[1-9]|\.\d[1-9])"
        else:
            frac_pat = r"\." + re.escape(frac) + r"0*"
            right_bound = r"(?!\d)"
        left_bound = r"(?<!\d)" if not currency else ""
        return re.compile(left_bound + cur_pat + int_pat + frac_pat + right_bound)
    if _TIME_TERM_RE.match(norm):
        return re.compile(r"(?<!\d)" + re.escape(norm) + r"(?!\d)")
    parts = [re.escape(piece) for piece in norm.split(" ")]
    body = r"\s+".join(parts)
    prefix = r"(?<!\d)" if norm and norm[0].isdigit() else ""
    suffix = r"(?!\d)" if norm and norm[-1].isdigit() else ""
    return re.compile(prefix + body + suffix)


def _term_matches(haystack_norm: str, term: str) -> bool:
    return bool(_term_pattern(term).search(haystack_norm))


def _mentioning(sentences: List[str], terms: List[str]) -> List[str]:
    patterns = [_term_pattern(term) for term in terms]
    return [sentence for sentence in sentences if any(p.search(_normalize_match_text(sentence)) for p in patterns)]


def _mentioning_all(sentences: List[str], terms: List[str]) -> List[str]:
    patterns = [_term_pattern(term) for term in terms]
    return [sentence for sentence in sentences if all(p.search(_normalize_match_text(sentence)) for p in patterns)]


def _clause_mentions_term(clause_norm: str, terms: List[str]) -> bool:
    if any(_term_matches(clause_norm, term) for term in terms):
        return True
    words = [w for term in terms for w in re.findall(r"[a-z]{4,}", _normalize_match_text(term))]
    return any(w in clause_norm for w in words)


def _has_overreach_negation(sentence: str, terms: List[str]) -> bool:
    norm = _normalize_match_text(sentence)
    for clause in re.split(r"[;:]|\s+-{2,}\s+", norm):
        if not clause.strip() or not _clause_mentions_term(clause, terms):
            continue
        for match in _OVERREACH_EXIST_RE.finditer(clause):
            before = clause[: match.start()]
            if re.search(r"\b(?:whether|if)\b", before):
                continue
            return True
        if _OVERREACH_ABSENCE_RE.search(clause):
            return True
    return False


def _is_unknown_statement(sentence: str, terms: List[str]) -> bool:
    return bool(_UNKNOWN_RE.search(sentence)) and not _has_overreach_negation(sentence, terms)


def _copy_text(text: str, note_heading: Optional[str]) -> str:
    if not note_heading or not note_heading.strip():
        return text
    marker = note_heading.strip().lower()
    kept: List[str] = []
    skip_level: Optional[int] = None
    for line in text.splitlines(keepends=True):
        heading = re.match(r"^(#{1,6})\s+(.*)$", line.strip())
        if heading:
            level = len(heading.group(1))
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if skip_level is None and marker in heading.group(2).lower():
                skip_level = level
                continue
        if skip_level is None:
            kept.append(line)
    return "".join(kept)


def validate_artifact(text: str, data: Dict[str, Any]) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    for code, pattern in _INTERNAL_NOTE_PATTERNS:
        count = len(pattern.findall(text))
        if count:
            issues.append({"code": "internal_note_" + code, "count": count})
    sentences = [part for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]
    claims = [
        part
        for part in sentences
        if not part.lstrip().startswith("#") and not _TABLE_SEP_RE.match(part.strip())
    ]
    normalized_text = _normalize_match_text(text)
    for key, label in (("required_items", "required_item"), ("conflicts", "conflict"), ("negative_claims", "negative_claim")):
        entries = data.get(key)
        if not isinstance(entries, list):
            continue
        for index, entry in enumerate(entries, start=1):
            if not isinstance(entry, dict):
                continue
            terms = _terms_for(entry)
            if terms is None:
                continue
            status = (_text(entry.get("status")) or "").lower()
            ref = "%s[%d]" % (label, index)
            if key == "required_items" and status == "present":
                if any(not _term_matches(normalized_text, term) for term in terms):
                    issues.append({"code": "required_term_missing", "item": ref})
            elif key in ("required_items", "negative_claims") and status == "unknown_if_mentioned":
                found = _mentioning_all(claims, terms)
                if any(not _is_unknown_statement(sentence, terms) for sentence in found):
                    issues.append({"code": label + "_asserted", "item": ref})
            elif key in ("required_items", "negative_claims") and status == "unknown":
                found = _mentioning_all(claims, terms)
                if not found:
                    issues.append({"code": label + "_not_disclosed", "item": ref})
                elif any(not _is_unknown_statement(sentence, terms) for sentence in found):
                    issues.append({"code": label + "_asserted", "item": ref})
            elif key == "conflicts" and status == "unresolved":
                if any(_term_matches(normalized_text, term) for term in terms):
                    issues.append({"code": "conflict_term_in_copy", "item": ref})
            elif key == "conflicts" and status == "disclosed":
                found = _mentioning(claims, terms)
                if any(not _term_matches(normalized_text, term) for term in terms):
                    issues.append({"code": "conflict_term_missing", "item": ref})
                elif not any(_CONFLICT_RE.search(sentence) for sentence in found):
                    issues.append({"code": "conflict_not_disclosed", "item": ref})
            elif key == "conflicts" and status == "resolved":
                found = _mentioning(claims, terms)
                if not found or not any(_RESOLUTION_RE.search(s) or _CONFLICT_RE.search(s) for s in found):
                    issues.append({"code": "conflict_not_resolved", "item": ref})
    return issues


def load_artifact(path_text: str) -> str:
    path = Path(path_text)
    if not path.is_file():
        raise TraceInputError("artifact file not found")
    try:
        if path.stat().st_size > MAX_ARTIFACT_BYTES:
            raise TraceInputError("artifact file exceeds input bound")
        raw = path.read_bytes()
    except OSError:
        raise TraceInputError("artifact file unreadable")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise TraceInputError("artifact file is not valid UTF-8")

def load_trace(path_text: str) -> Any:
    path = Path(path_text)
    if not path.is_file():
        raise TraceInputError("trace file not found")
    try:
        size = path.stat().st_size
    except OSError:
        raise TraceInputError("trace file unreadable")
    if size > MAX_TRACE_BYTES:
        raise TraceInputError("trace file exceeds input bound")
    try:
        raw = path.read_bytes()
    except OSError:
        raise TraceInputError("trace file unreadable")
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise TraceInputError("trace file is not valid JSON")


def _emit(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=True, separators=(",", ":")))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a compact evidence trace for missing, duplicate, uninspected, and unused sources."
    )
    parser.add_argument("trace", help="path to a JSON evidence trace file")
    parser.add_argument(
        "--artifact",
        help="optional path to the finished text, checked against the trace's required_items, conflicts, and negative_claims and scanned for internal notes",
    )
    parser.add_argument("--note-heading", help="heading text of a requester-note section to leave out of the copy check")
    args = parser.parse_args(argv)
    try:
        data = load_trace(args.trace)
        artifact_text = _copy_text(load_artifact(args.artifact), args.note_heading) if args.artifact else None
    except TraceInputError as exc:
        _emit({"ok": False, "status": "invalid_input", "error": "invalid_input", "message": str(exc)})
        return 2
    result = validate_trace(data)
    if artifact_text is not None and isinstance(data, dict):
        extra = validate_artifact(artifact_text, data)
        if extra:
            result["issues"] = sorted(
                result["issues"] + extra,
                key=lambda item: (item.get("code", ""), str(item.get("item", ""))),
            )
            result["issue_count"] = len(result["issues"])
            result["ok"] = False
            result["status"] = "insufficient"
    _emit(result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException:
        print(json.dumps({"ok": False, "status": "invalid_input", "error": "internal_error"}, separators=(",", ":")))
        raise SystemExit(2)
