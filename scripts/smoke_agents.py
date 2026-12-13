"""Manual smoke test: one question per route against the live stack.

Run: PYTHONPATH=app uv run python scripts/smoke_agents.py
"""
from kmu_rag.answer import answer

CASES = [
    ("user", "How many sick days do employees get per year?"),
    ("user", "Wie hoch ist der Gesamtumsatz pro Produktkategorie in den Verkaufsdaten?"),
    ("manager", "Wie hoch sind die gesamten Ausgaben pro Lieferant?"),
    ("user", "Wie hoch sind die gesamten Ausgaben pro Lieferant?"),
    ("user", "Wie ist das Wetter heute in Innsbruck?"),
    ("user", "Wer ist der Geschäftsführer des Mondes?"),
]

for role, question in CASES:
    r = answer(question, role=role)
    print("=" * 100)
    print(f"[{role}] {question}")
    print(f"route={r.route} ({r.route_reason}) runs={r.runs} gave_up={r.gave_up} {r.latency_ms} ms")
    for s in r.steps:
        print(f"  - {s.name:14s} {s.ms:6d} ms  {s.detail}")
    print(f"ANSWER: {r.answer}")
    print("SOURCES: " + ", ".join(f"[{s.index}] {s.source_id}" for s in r.sources))
