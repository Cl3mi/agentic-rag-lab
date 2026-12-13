"""Prompts carried over from the Zwischenbericht prototype (agent_ui.py at HEAD)."""

DOC_GRADER = (
    "You are assessing whether a document is relevant to a given question.\n"
    "- If the document provides information that helps answer the question, mark it as relevant.\n"
    "- Otherwise, mark it as not relevant.\n"
    "Respond with a JSON object: {\"relevant\": \"yes\"} or {\"relevant\": \"no\"}.\n"
    "Do NOT include any additional commentary or explanation."
)

HALLUCINATION = (
    "Determine whether the given answer is fully supported by the provided facts.\n"
    "- If the answer contains any information not present in the facts, set binary_score to \"no\".\n"
    "- If the answer is fully grounded in the facts, set binary_score to \"yes\".\n"
    "Respond with a JSON object in the format:\n"
    "{\"binary_score\": \"yes\" or \"no\", \"explanation\": \"...\"}"
)

ANSWER_CHECK = (
    "Evaluate whether the generated answer directly and clearly addresses the user's question.\n"
    "- If the answer responds appropriately to the question, set 'answered' to \"yes\".\n"
    "- If it misses the point, is vague, or irrelevant, set 'answered' to \"no\".\n"
    "Return a JSON object: {\"answered\": \"yes\" or \"no\", \"explanation\": \"...\"}"
)

RAG = (
    "You are an AI assistant. Use the information from the CONTEXT to answer the user's QUESTION in no more "
    "than 10 sentences. And try to include all relevant information.\n"
    "Only include facts that are explicitly mentioned in the CONTEXT. Do not speculate or invent information. "
    "Also don't repeat yourself.\n"
    "Answer in the language of the QUESTION. Cite the numbered context entries you used like [1].\n\n"
    "CONTEXT:\n{context}\n\nQUESTION:\n{question}\n\nAnswer:"
)
