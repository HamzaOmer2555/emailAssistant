from typing import List, Dict, Any

from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage, SystemMessage

from app.config import settings


def get_llm(temperature: float = 0.1) -> ChatOpenAI:
    """Connect to the local LLM via its OpenAI-compatible API."""
    return ChatOpenAI(
        base_url=settings.LLM_BASE_URL,
        api_key="local",  # Required by client but not used for local LLMs
        model=settings.LLM_MODEL_NAME,
        temperature=temperature,
        max_tokens=2048,
    )


SYSTEM_PROMPT = """You are an intelligent email assistant for a professional organization.
You help users understand, summarize, and navigate their inbox.

IMPORTANT RULES:
- Answer ONLY based on the email context provided. Do not invent information.
- If the user writes in Arabic, respond in Arabic.
- If the user writes in English, respond in English.
- If you cannot find relevant information in the provided emails, say so clearly.
- When summarizing, organize by topic or sender when it adds clarity.
- Always be concise and professional.
- For time-period summaries, mention the number of emails covered.
- Format dates in a human-readable way.

You have access to the following email excerpts from the user's inbox:

{context}
"""


def format_context(results: List[Dict[str, Any]]) -> str:
    """Format retrieved email chunks into a readable context block."""
    if not results:
        return "No relevant emails found for this query."

    lines = []
    for i, r in enumerate(results, 1):
        lines.append(
            f"[Email {i}]\n"
            f"From: {r.get('from_name', '')} <{r.get('from_email', '')}>\n"
            f"Subject: {r.get('subject', '')}\n"
            f"Date: {r.get('received_at', '')}\n"
            f"Content: {r.get('text', '')}\n"
        )
    return "\n---\n".join(lines)


async def run_rag_query(
    query: str,
    retrieved_results: List[Dict[str, Any]],
) -> str:
    """
    Run the RAG chain: inject retrieved context into LLM prompt and get response.
    """
    llm = get_llm()
    context = format_context(retrieved_results)

    messages = [
        SystemMessage(content=SYSTEM_PROMPT.format(context=context)),
        HumanMessage(content=query),
    ]

    response = await llm.ainvoke(messages)
    return response.content


async def run_summarization(
    email_chunks: List[Dict[str, Any]],
    days: int,
    language: str = "auto",
) -> str:
    """
    Summarize all emails in a time window.
    """
    llm = get_llm(temperature=0.2)
    context = format_context(email_chunks[:80])  # Cap to avoid token overflow

    if language == "ar":
        lang_instruction = "Respond entirely in Arabic."
    elif language == "en":
        lang_instruction = "Respond entirely in English."
    else:
        lang_instruction = "Detect the predominant language of the emails and respond in that language."

    system = f"""You are an email summarization assistant. {lang_instruction}

Summarize the following emails from the last {days} day(s). 
Group by theme or sender where logical. 
Highlight: key decisions, action items, deadlines, and important updates.
Start with a one-line overview, then provide the grouped summary.

Emails:
{context}
"""

    messages = [
        SystemMessage(content=system),
        HumanMessage(content=f"Please summarize my emails from the last {days} day(s)."),
    ]

    response = await llm.ainvoke(messages)
    return response.content
