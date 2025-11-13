import os
import json
import re
import logging
import numpy as np
import faiss
from sentence_transformers import SentenceTransformer

# -----------------------------
# Load Knowledge Base
# -----------------------------
model = SentenceTransformer("all-MiniLM-L6-v2")
index = None
knowledge_base = []

def load_knowledge_base():
    global index, knowledge_base
    if knowledge_base:
        return  # already loaded
    
    kb_path = os.path.join(os.path.dirname(__file__), "seed_data.json")
    if not os.path.exists(kb_path):
        raise FileNotFoundError("seed_data.json not found in utils folder.")
    
    with open(kb_path, "r") as f:
        knowledge_base = json.load(f)
    
    embeddings = [model.encode(d["error_pattern"]) for d in knowledge_base]
    dim = len(embeddings[0])
    index = faiss.IndexFlatL2(dim)
    index.add(np.array(embeddings, dtype="float32"))
    logging.info(f"Loaded {len(embeddings)} knowledge entries (dim={dim})")


# -----------------------------
# Gemini Integration
# -----------------------------
try:
    import google.generativeai as genai
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    if GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
        gemini_model = genai.GenerativeModel('gemini-2.5-flash')
        print("Google Gemini initialized successfully.")
    else:
        gemini_model = None
        print("GEMINI_API_KEY not found in environment variables.")
except ImportError:
    gemini_model = None
    print("google-generativeai not installed. Run: pip install google-generativeai")


def analyze_with_gemini(query: str) -> dict:
    """Generate remediation using Gemini if vector confidence is low."""
    if not gemini_model:
        return {
            "root_cause": "Configuration Error",
            "remediation": "Gemini API not configured. Please set GEMINI_API_KEY.",
            "confidence": 0.0
        }

    try:
        prompt = f"""
You are a senior DevOps SRE engineer analyzing this incident log.

Error Log:
{query}

Respond ONLY in this structured JSON format:
{{
  "root_cause": "...",
  "remediation": "...",
  "confidence": 0.9
}}

Be concise, technical, and clear.
"""

        response = gemini_model.generate_content(prompt)
        text = response.text.strip()

        try:
            result = json.loads(text)
        except json.JSONDecodeError:
            result = {
                "root_cause": "Could not parse structured output.",
                "remediation": text,
                "confidence": 0.6
            }

        return {
            "root_cause": result.get("root_cause", "Unknown issue"),
            "remediation": result.get("remediation", "No remediation found."),
            "confidence": float(result.get("confidence", 0.7))
        }

    except Exception as e:
        logging.error(f"Gemini API error: {str(e)}")
        return {
            "root_cause": "Gemini API Error",
            "remediation": f"Failed to analyze with Gemini: {e}",
            "confidence": 0.0
        }


# -----------------------------
# Combined Logic
# -----------------------------
def find_remediation(query: str) -> dict:
    """First search in FAISS, fallback to Gemini if confidence < 0.6."""
    load_knowledge_base()

    query_emb = model.encode(query)
    D, I = index.search(np.array([query_emb], dtype="float32"), k=1)
    similarity = float(np.exp(-D[0][0]))  # convert L2 distance to pseudo-confidence

    best = knowledge_base[I[0][0]]
    root_cause = best["root_cause"]
    remediation = best["remediation"]

    # If low confidence — call Gemini
    if similarity < 0.6:
        logging.info(f"Low vector confidence ({similarity:.2f}). Using Gemini fallback.")
        ai_result = analyze_with_gemini(query)
        return ai_result

    logging.info(f"Found in vector DB (confidence={similarity:.2f})")
    return {
        "root_cause": root_cause,
        "remediation": remediation,
        "confidence": round(similarity, 2)
    }
