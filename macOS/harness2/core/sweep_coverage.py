"""Aggregate observation coverage across sweep domains."""
from .coverage_summary import coverage_summary
from .observation_totals import sum_observation_counts


def summarize_coverage(rows, modes, domain_task_counts):
    """Count tasks with observations separately from rollout observations."""
    if len(set(modes)) != len(modes):
        raise ValueError("duplicate mode")
    for count in domain_task_counts.values():
        if type(count) is not int or count < 0:
            raise ValueError("invalid domain task count")
    by_domain = {}
    for row in rows:
        domain = row.get("domain")
        if domain not in domain_task_counts or domain in by_domain:
            raise ValueError("unknown or duplicate domain")
        by_domain[domain] = row
    totals, known, unknown = {}, {}, {}
    for mode in modes:
        items = []
        n = 0
        for domain, total in domain_task_counts.items():
            row = by_domain.get(domain, {})
            counts = (row.get("observation_counts") or {}).get(mode)
            task_count = (row.get("observation_tasks") or {}).get(mode)
            missing = (row.get("observation_unknown_tasks") or {}).get(mode)
            if counts is None and task_count is None:
                if missing is not None and missing != total:
                    raise ValueError("inconsistent unknown task count")
                continue
            if counts is None or type(task_count) is not int or not 0 <= task_count <= total:
                raise ValueError("invalid observation task count")
            if missing is not None and (type(missing) is not int or missing != total - task_count):
                raise ValueError("inconsistent observation task count")
            sum_observation_counts([counts])
            items.append(counts)
            n += task_count
        if items:
            totals[mode] = sum_observation_counts(items)
            known[mode] = n
        unknown[mode] = sum(domain_task_counts.values()) - n
    known, unknown = coverage_summary(known, unknown, modes)
    return {"observation_counts": totals, "observation_tasks": known,
            "observation_unknown_tasks": unknown}
