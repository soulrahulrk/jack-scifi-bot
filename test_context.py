import unittest
from unittest.mock import patch
from rag import SciFiRAG


def hit(score, year, text, kind="plot_long"):
    return {"score": score, "chunk": {"title": "Dune", "year": year,
            "text": text, "chunk_type": kind}}


class Context(unittest.TestCase):
    def test_keep_remakes_and_prefer_relevance(self):
        hits = [hit(.3, 1984, "metadata", "metadata"), hit(.8, 1984, "plot"),
                hit(.9, 2021, "new"), hit(1, 2000, " ")]
        selected = SciFiRAG().compress_context(hits)
        self.assertEqual([r["chunk"]["text"] for r in selected], ["new", "plot"])

    @patch("rag.MAX_CONTEXT_TOKENS", 2)
    def test_budget_without_mutation(self):
        first = hit(.9, 1984, "123456789")
        selected = SciFiRAG().compress_context([first])
        self.assertEqual(selected[0]["chunk"]["text"], "12345678")
        self.assertEqual(first["chunk"]["text"], "123456789")
