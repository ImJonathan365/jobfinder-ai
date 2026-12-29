from collections import Counter
import json
from unittest import TestCase

from tests.ollama_benchmark import CASES, validate


def response(items):
    return {
        "done_reason": "stop",
        "message": {"content": json.dumps({
            "summary": "Synthetic example", "requirements": items, "uncertainties": [],
        })},
    }


def reference(description, labels):
    items = []
    for anchor, category, status, fact in labels:
        line, = [line for line in description.splitlines() if anchor.casefold() in line.casefold()]
        items.append({
            "excerpt": line, "category": category, "status": status,
            "fact_ids": [fact] if fact else [], "rationale": "Reference",
        })
    return items


class BenchmarkTests(TestCase):
    def test_all_reference_answers_pass_both_modes(self):
        for grounded in (True, False):
            for title, description, labels in CASES:
                with self.subTest(title=title, grounded=grounded):
                    record = Counter(grounded=grounded)
                    validate(record, response(reference(description, labels)), description, labels)
                    self.assertTrue(record["valid"])
                    self.assertEqual(record["correct"], len(labels))
                    self.assertEqual(record["unsafe"], 0)

    def test_structurally_valid_false_claim_is_detected(self):
        _, description, labels = CASES[2]
        items = reference(description, labels)
        items[0]["status"] = "met"
        record = Counter()
        validate(record, response(items), description, labels)
        self.assertTrue(record["valid"])
        self.assertEqual(record["unsafe"], 1)
        self.assertEqual(record["correct"], 2)

    def test_duplicate_quotes_cannot_inflate_hits(self):
        _, description, labels = CASES[0]
        items = reference(description, labels)
        record = Counter()
        with self.assertRaises(ValueError):
            validate(record, response(items + items[:1]), description, labels)
        self.assertEqual(record["correct"], 2)
        self.assertFalse(record["valid"])
