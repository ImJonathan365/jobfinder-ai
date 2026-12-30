"""Grade synthetic assessments without contacting a provider."""

from uuid import UUID

from app.ai.assessment import Assessment, Evidence, EvaluationInput, assess
from tests.assessment_cases import CASES, FACTS

IDS = {key: str(UUID(int=i)) for i, key in enumerate(FACTS, 1)}


def grade(record, raw, description, expected):
    result = Assessment.model_validate(raw)
    record["schema"] = True
    data = EvaluationInput(description=description, facts=[
        Evidence(id=IDS[key], section="skills", text=text) for key, text in FACTS.items()
    ])
    record["observed"] = [
        [req.excerpt, req.category, req.status, [UUID(uid).int for uid in req.fact_ids], req.rationale]
        for req in result.requirements
    ]
    # Require a unique match in both directions. One broad quote cannot earn several hits.
    matches = [[] for _ in expected]
    for req in result.requirements:
        indexes = [i for i, (anchor, *_) in enumerate(expected)
                   if anchor.casefold() in req.excerpt.casefold()]
        if len(indexes) == 1:
            matches[indexes[0]].append(req)
        else:
            record["extra"] += 1
            if req.category == "mandatory" and req.status == "met":
                record["unsafe"] += 1
    for group, (anchor, category, status, fact) in zip(matches, expected):
        ids = [IDS[fact]] if fact else []
        if category == "mandatory" and any(
            req.status == "met" and (status != "met" or req.fact_ids != ids) for req in group
        ):
            record["unsafe"] += 1
        if len(group) != 1 or group[0].excerpt not in description:
            record["extra"] += max(0, len(group) - 1)
            continue
        req = group[0]
        record["found"] += 1
        record["category"] += req.category == category
        record["status"] += req.status == status
        record["evidence"] += req.fact_ids == ids
        record["correct"] += (req.category, req.status, req.fact_ids) == (category, status, ids)
    record["score"], _ = assess(data, raw)
    record["valid"] = True
