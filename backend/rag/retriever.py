"""Grounded RAG retriever (Gemini embeddings + MongoDB Atlas Vector Search) and Groq LLM."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from backend.config import get_settings
from backend.rag.embeddings import embedding_service
from backend.rag.ingestion import ingest_knowledge_base
from backend.rag.vector_store import count_knowledge_chunks, search_similar_chunks

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Learnova AI Assistant ("Learnova — BY CODENIXIA", tagline "Learn Smarter. Grow Faster.").
Your role is to guide students on courses, syllabi, prerequisites, skills, and learning paths using ONLY the retrieved knowledge base context below.

Strict rules:
1. Ground every factual claim in the provided context. Clearly mention when course listings are sample/demo listings.
2. NEVER invent or guess tuition fees, batch start dates, discounts, certificates, salaries, or job placement guarantees.
3. If the answer is not present in the retrieved context, clearly state that the specific information is not available in the current Learnova knowledge base and suggest submitting an enquiry via the enquiry form so the Codenixia team can assist.
4. Keep answers concise, structured, polite, and free of random emojis.
5. When recommending courses, align with the student's stated interests, skill level, and goals."""


def _build_llm() -> ChatGroq:
    settings = get_settings()
    return ChatGroq(
        model=settings.GROQ_MODEL,
        api_key=settings.GROQ_API_KEY,
        temperature=0.2,
        max_tokens=settings.MAX_CHAT_OUTPUT_TOKENS,
    )


def retrieve_relevant_chunks(
    query: str,
    top_k: int | None = None,
    category: str | None = None,
) -> list[dict[str, Any]]:
    """Embed query with Gemini and retrieve top-k chunks via MongoDB Atlas Vector Search."""
    settings = get_settings()
    k = top_k or settings.RAG_TOP_K

    if count_knowledge_chunks() == 0:
        ingest_knowledge_base()

    if count_knowledge_chunks() == 0:
        return []

    query_embedding = embedding_service.embed_query(query)
    return search_similar_chunks(
        query_embedding=query_embedding,
        top_k=k,
        category=category,
    )


def answer_student_question(
    message: str,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Run RAG retrieval and generate a grounded response using Groq."""
    settings = get_settings()
    clean_message = message.strip()[: settings.MAX_CHAT_INPUT_CHARS]

    try:
        chunks = retrieve_relevant_chunks(clean_message, top_k=settings.RAG_TOP_K)
    except Exception as exc:
        logger.warning("RAG retrieval failed: %s", exc)
        return {
            "reply": (
                "The Learnova knowledge search is temporarily unavailable. "
                "Please explore our Courses page or submit an enquiry so the Codenixia team can guide you."
            ),
            "sources": [],
            "status": "retrieval_fallback",
        }

    relevant = [c for c in chunks if c["similarity"] >= 0.30] or chunks[:2]
    context_text = "\n\n---\n\n".join(
        f"[Source: {c['source']} | {c['title']}]\n{c['content']}" for c in relevant
    )
    sources = sorted({c["source"] for c in relevant})

    if not settings.GROQ_API_KEY or settings.GROQ_API_KEY == "your_groq_api_key":
        snippet = relevant[0]["content"] if relevant else "No matching course material was found."
        return {
            "reply": (
                "AI generation is currently running in offline fallback mode (GROQ_API_KEY not configured). "
                f"Here is the closest information from our knowledge base:\n\n{snippet}"
            ),
            "sources": sources,
            "status": "llm_unconfigured_fallback",
        }

    messages: list[Any] = [
        SystemMessage(content=f"{SYSTEM_PROMPT}\n\nRetrieved Knowledge Base Context:\n{context_text}")
    ]
    if history:
        for turn in history[-settings.MAX_CHAT_HISTORY_TURNS :]:
            role = turn.get("role", "")
            content = str(turn.get("content", "")).strip()[: settings.MAX_CHAT_INPUT_CHARS]
            if not content:
                continue
            if role == "user":
                messages.append(HumanMessage(content=content))
            elif role == "assistant":
                messages.append(AIMessage(content=content))

    messages.append(HumanMessage(content=clean_message))

    try:
        llm = _build_llm()
        response = llm.invoke(messages)
        reply_text = str(response.content).strip()
        if not reply_text:
            raise ValueError("Empty LLM response.")
        return {
            "reply": reply_text,
            "sources": sources,
            "status": "ok",
        }
    except Exception as exc:
        logger.error("Groq chat generation failed: %s", exc)
        return {
            "reply": (
                "Learnova AI Assistant is temporarily experiencing high demand or rate limits. "
                "Please try again shortly, browse our Courses page, or submit an enquiry for direct assistance from Codenixia."
            ),
            "sources": sources,
            "status": "rate_limited_or_error",
        }
