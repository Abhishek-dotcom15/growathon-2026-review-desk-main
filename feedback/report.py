"""Build all views and exports from one immutable set of accepted evidence."""

from collections import Counter, defaultdict
from datetime import date
import html
import re

from .taxonomy import CATEGORIES, TAXONOMY_VERSION


def fraction(numerator, denominator):
    return f"{numerator}/{denominator} ({100 * numerator / denominator:.1f}%)" if denominator else "No analyzed reviews"


def build_report(state):
    reviews = state["reviews"]
    run = dict(state["run"])
    intake_counts = Counter(row["bucket"] for row in state["rows"])
    intake = {key: intake_counts[key] for key in ("accepted", "duplicate", "conflict", "invalid")}
    intake["total"] = len(state["rows"])
    statuses = Counter(r["state"] for r in reviews)
    coverage = {key: statuses[key] for key in ("analyzed", "pending", "processing", "needs_inspection")}
    analyzed = coverage["analyzed"]
    coverage.update(eligible=len(reviews), partial=analyzed < len(reviews))
    sentiments = dict.fromkeys(("positive", "negative", "mixed", "neutral"), 0)
    grouped = defaultdict(list)
    for review in reviews:
        if review["state"] != "analyzed":
            continue
        sentiments[review["sentiment"]] += 1
        for index, observation in enumerate(review["observations"]):
            item = dict(observation, review_id=review["review_id"], row_no=review["row_no"], index=index)
            grouped[(item["category"], item["polarity"])].append(item)

    cards, strengths = [], []
    for category, (label, owner, action, measure) in CATEGORIES.items():
        positive = sorted(grouped[category, "positive"], key=lambda x: (x["review_id"], x["start"]))
        if positive:
            ids = sorted({o["review_id"] for o in positive})
            strengths.append(dict(category=category, label=label, count=len(ids), ids=ids, evidence=positive))
        negative = sorted(grouped[category, "negative"],
                          key=lambda x: (not x["blocked"], x["review_id"], x["start"]))
        if not negative:
            continue
        ids = sorted({o["review_id"] for o in negative})
        blockers = len({o["review_id"] for o in negative if o["blocked"]})
        examples = {}
        for observation in negative:
            examples.setdefault(observation["review_id"], observation)
        baseline = fraction(blockers if category == "checkout" else len(ids), analyzed)
        if category == "other":
            baseline = f"{len(ids)} general complaint reviews to inspect"
        cards.append(dict(category=category, label=label, ids=ids, count=len(ids), blockers=blockers,
                          evidence=list(examples.values())[:2], counterexample=positive[0] if positive else None,
                          owner=owner, action=action, measure=measure, baseline=baseline))
    cards.sort(key=lambda c: (-c["count"], -c["blockers"], c["category"]))
    strengths.sort(key=lambda c: (-c["count"], c["category"]))
    if cards:
        top = cards[0]
        summary = f"Investigate {top['label'].lower()} first. {top['count']} of {analyzed} analyzed reviews raised this issue."
    elif analyzed:
        summary = "No complaints were observed in the analyzed reviews."
    else:
        summary = "No reviews have been analyzed. Check the intake and processing diagnostics."
    limitations = [
        "Frequencies describe this batch of reviews. A customer can raise more than one issue.",
        "A matching quote establishes traceability. A person should verify the interpretation and investigate the cause.",
        "Matching source IDs and text are counted once. Identical text in separately identified or unidentified rows is retained.",
        "Email and phone redaction is best effort. Only share authorized text. English and Spanish quality is measured separately.",
    ]
    if coverage["partial"]:
        limitations.insert(0, "Partial coverage. Rates use only analyzed reviews and can change as more evidence is accepted.")
    return dict(run=run, rows=state["rows"], reviews=reviews, corrections=state.get("corrections", []),
                taxonomy_version=TAXONOMY_VERSION, intake=intake, coverage=coverage, sentiments=sentiments,
                complaint_count=sentiments["negative"] + sentiments["mixed"],
                praise_count=sentiments["positive"] + sentiments["mixed"], strengths=strengths,
                summary=summary, cards=cards, limitations=limitations)


def compare_periods(report, start1, end1, start2, end2):
    try:
        dates = [date.fromisoformat(s) for s in (start1, end1, start2, end2)]
    except (ValueError, TypeError):
        raise ValueError("Supply four valid ISO dates (YYYY-MM-DD).") from None
    first, last, next_first, next_last = dates
    if not first <= last < next_first <= next_last:
        raise ValueError("Choose two ordered, non-overlapping periods. Endpoints are inclusive.")
    periods, counts = [], []
    for start, end in ((first, last), (next_first, next_last)):
        members = [r for r in report["reviews"] if r.get("date") and start.isoformat() <= r["date"] <= end.isoformat()]
        usable = [r for r in members if r["state"] == "analyzed"]
        if not usable:
            raise ValueError("Each period needs at least one dated, analyzed review.")
        counter = Counter()
        for review in usable:
            counter.update({o["category"] for o in review["observations"] if o["polarity"] == "negative"})
        periods.append(dict(start=start.isoformat(), end=end.isoformat(), eligible=len(members),
                            analyzed=len(usable), small_sample=len(usable) < 10))
        counts.append(counter)
    categories = []
    for category, definition in CATEGORIES.items():
        a, b = (counter[category] for counter in counts)
        rate_a, rate_b = 100 * a / periods[0]["analyzed"], 100 * b / periods[1]["analyzed"]
        categories.append(dict(category=category, label=definition[0], first_count=a, second_count=b,
                               first_rate=round(rate_a, 1), second_rate=round(rate_b, 1),
                               delta_pp=round(rate_b - rate_a, 1)))
    a, b = periods
    return dict(periods=periods, categories=categories,
                coverage_changed=a["analyzed"] * b["eligible"] != b["analyzed"] * a["eligible"])


def _plain(value):
    flat = " ".join(str(value or "").split())
    return re.sub(r"([\\`*_{}\[\]()#+!|~])", r"\\\1", html.escape(flat, quote=False))


def _citation(observation):
    return f"{observation['review_id']} (CSV row {observation['row_no']}) · “{_plain(observation['quote'])}”"


def render_markdown(report):
    run, cov, intake = report["run"], report["coverage"], report["intake"]
    n = cov["analyzed"]
    lines = ["# Customer feedback improvement report", "", report["summary"], "",
             f"**{'Synthetic sample' if run.get('sample') else 'Uploaded review batch'}** · "
             f"{'Partial' if cov['partial'] else 'Complete'} · revision {report.get('revision', 1)}",
             f"Run {_plain(run['id'])} · {_plain(report.get('snapshot_at') or run['created_at'])}",
             f"Analysis by {_plain(run['provider'])} / {_plain(run['model'])} · {_plain(run['version'])} · "
             f"taxonomy {_plain(report['taxonomy_version'])}", "", "## Coverage", "",
             f"{intake['total']} rows received. {intake['accepted']} accepted, {intake['duplicate']} duplicates, "
             f"{intake['conflict']} conflicts and {intake['invalid']} invalid.",
             f"{n}/{cov['eligible']} eligible reviews analyzed. {cov['needs_inspection']} need inspection, "
             f"{cov['pending']} pending, {cov['processing']} processing.",
             f"Provider attempts {run.get('calls', 0)}/{run.get('budget', 0)}."]
    if run.get("reason"):
        lines.append(f"Run diagnostic · {_plain(run['reason'])}")
    if run.get("usage_reports"):
        lines.append(f"Reported tokens · {run['tokens']}")
    if n:
        lines.extend(["", "## Sentiment", "", "| Sentiment | Reviews |", "|---|---:|"])
        lines.extend(f"| {label.title()} | {count} |" for label, count in report["sentiments"].items())
        lines.extend(["", f"Any complaint · {fraction(report['complaint_count'], n)}",
                      f"Any praise · {fraction(report['praise_count'], n)}", "", "## Strengths", ""])
        if not report["strengths"]:
            lines.append("No explicit praise in the analyzed reviews.")
        for strength in report["strengths"]:
            lines.append(f"- **{strength['label']}** · {fraction(strength['count'], n)} · {_citation(strength['evidence'][0])}")
    for rank, card in enumerate(report["cards"], 1):
        lines.extend(["", f"## {rank}. {card['label']}", "",
                      f"Affected · {fraction(card['count'], n)}. Explicitly blocked · {card['blockers']}.",
                      f"Supporting reviews · {', '.join(card['ids'])}", ""])
        lines.extend(f"- {_citation(o)}" for o in card["evidence"])
        contrasting = card["counterexample"]
        lines.extend(["", "Contrasting experience · " + (_citation(contrasting) if contrasting else "None observed in this category."),
                      "", f"Suggested owner · {card['owner']}", f"Proposed investigation · {card['action']}",
                      f"Follow-up · {card['measure']}. Baseline · {card['baseline']}."])
    lines.extend(["", "## Evidence and diagnostics", ""])
    for review in report["reviews"]:
        lines.append(f"- **{review['review_id']}** · CSV row {review['row_no']} · "
                     f"{_plain(review.get('sentiment') or review['state'])}"
                     + (f" · {_plain(review['reason'])}" if review.get("reason") else ""))
        for o in review["observations"]:
            lines.append(f"  - {CATEGORIES[o['category']][0]} · {o['polarity']} · “{_plain(o['quote'])}”")
    for row in report["rows"]:
        if row.get("reason"):
            lines.append(f"- CSV row {row['row_no']} · {_plain(row['bucket'])} · {_plain(row['reason'])}")
    if report.get("corrections"):
        lines.extend(["", "## Human corrections", ""])
        for edit in report["corrections"]:
            old, new = edit["original"], edit["corrected"]
            lines.append(f"- {_plain(edit['review_id'])} · revision {edit['revision']} · "
                         f"{CATEGORIES[old['category']][0]} / {old['polarity']} → "
                         f"{CATEGORIES[new['category']][0]} / {new['polarity']} · {_plain(edit['reason'])}")
    lines.extend(["", "## Limitations", ""] + ["- " + text for text in report["limitations"]])
    return "\n".join(lines) + "\n"
