"""Question in, cited answer out.

The model replies with short claims and the numbers of the sections behind them.
This file does everything that shouldn't be left to the model: it numbers and
labels the sections, rejects citations that weren't given, looks up the citation
details, and works out whether the question was answered.
"""

import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from html import escape
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel, Field

from policylens.answers.settings import WORDING, AnswerSettings, Wording

ANSWERED, PARTLY_ANSWERED, NOT_COVERED = "answered", "partly answered", "not covered"
UNKNOWN = "unknown"
I_DONT_KNOW = WORDING.not_covered
CITATION_FIELDS = ("chunk_id", "doc_id", "title", "chapter", "section", "heading", "first_page", "last_page", "status")


class AnswerError(Exception):
    """No answer could be made. This is a failure, and never means "not covered"."""


class UnreadableReply(AnswerError):
    """The model's reply breaks a rule, so none of it can be used."""


class Claim(BaseModel):
    text: str = Field(description="One short, complete sentence that answers part of the question")
    sections: list[int] = Field(description="Numbers of the sections that support this claim")


class ModelReply(BaseModel):
    """The only form the model may reply in."""

    claims: list[Claim] = Field(description="Empty if no section answers the question")
    missing: str | None = Field(description="What the sections don't answer, or null if they answer everything")


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cost_usd: float
    attempts: int
    model: str  # the name OpenAI returned, which shows if the model behind it changed


@dataclass(frozen=True)
class Answer:
    outcome: str
    claims: list[dict]  # {"text", "chunk_ids"}
    citations: list[dict]  # CITATION_FIELDS, one for each cited chunk
    missing: str | None
    sections_used: list[str]  # chunk IDs, in the order the model saw them
    usage: dict  # Usage, and the seconds for the whole answer

    def as_dict(self) -> dict:
        return asdict(self)


Search = Callable[[int, str, int], list[tuple[str, float]]]
Check = Callable[[ModelReply], None]  # raises UnreadableReply
# Sends the messages, runs the check on the reply, and may try again if it fails (model.py).
Ask = Callable[[list[BaseMessage], Check], tuple[ModelReply, Usage]]


@dataclass(frozen=True)
class Found:
    """Sections found by splitting the question, and what that cost (split.py)."""

    results: list[tuple[str, float]]
    details: dict  # the searches, any problem, and the tokens and cost


FindBySplitting = Callable[[Search, int, str, int], Found]


def plain(text: str) -> str:
    """Stop text from closing or opening one of our own tags, and so posing as another section."""
    return re.sub(r"<(?=\s*/?\s*(?:sections?|question)\b)", "&lt;", text, flags=re.IGNORECASE)


def show_section(number: int, chunk: dict) -> str:
    details = {
        "number": number,
        "status": chunk["status"],
        "document": f"{chunk['title']} ({chunk['doc_number']})",
        "effective": chunk["effective_date"],
        "policy_section": chunk["section"],
        "heading": chunk["heading"],
    }
    shown = " ".join(f'{name}="{escape(str(value))}"' for name, value in details.items() if value != UNKNOWN)
    return f"<section {shown}>\n{plain(chunk['text'])}\n</section>"


def write_messages(question: str, chunks: list[dict], instructions: str) -> list[BaseMessage]:
    """Our rules go in the system message. Everything we didn't write goes in the other one."""
    sections = "\n\n".join(show_section(number, chunk) for number, chunk in enumerate(chunks, start=1))
    return [
        SystemMessage(instructions),
        HumanMessage(f"<sections>\n{sections}\n</sections>\n\n<question>\n{plain(question)}\n</question>"),
    ]


def check_reply(reply: ModelReply, given: int) -> None:
    """R1: every claim points to sections the model was given. One bad claim rejects the whole reply."""
    for claim in reply.claims:
        if not claim.text.strip():
            raise UnreadableReply("the reply has an empty claim")
        if not claim.sections:
            raise UnreadableReply("the reply has a claim with no section")
        made_up = [number for number in claim.sections if not 1 <= number <= given]
        if made_up:
            raise UnreadableReply(f"the reply cites section {made_up[0]}, but only {given} were given")
    if not reply.claims and not (reply.missing or "").strip():
        raise UnreadableReply("the reply is empty")


def build_answer(reply: ModelReply, chunks: list[dict], usage: dict) -> Answer:
    """Turn a reply into an answer. The details of every citation come from the chunk (R2)."""
    check_reply(reply, len(chunks))
    missing = (reply.missing or "").strip() or None
    claims = [
        {
            "text": claim.text.strip(),
            "chunk_ids": [chunks[number - 1]["chunk_id"] for number in dict.fromkeys(claim.sections)],
        }
        for claim in reply.claims
    ]
    by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
    cited = dict.fromkeys(chunk_id for claim in claims for chunk_id in claim["chunk_ids"])
    if not claims:
        outcome = NOT_COVERED
    else:
        outcome = PARTLY_ANSWERED if missing else ANSWERED
    return Answer(
        outcome=outcome,
        claims=claims,
        citations=[{field: by_id[chunk_id][field] for field in CITATION_FIELDS} for chunk_id in cited],
        missing=missing,
        sections_used=list(by_id),
        usage=usage,
    )


def missing_note(missing: str | None, wording: Wording) -> str | None:
    """The line under a partial answer. Code writes it, so it says the same thing every time."""
    if not missing:
        return None
    # The 009 wording goes on after the missing part, so a full stop there would be doubled.
    ends_there = wording.missing.endswith("{missing}")
    return wording.missing.format(missing=missing if ends_there else missing.rstrip(" ."))


def as_text(answer: Answer, wording: Wording = WORDING) -> str:
    """The answer as a person would read it. Old policies are always labeled (R5)."""
    if answer.outcome == NOT_COVERED:
        return wording.not_covered
    citations = {citation["chunk_id"]: citation for citation in answer.citations}

    def source(chunk_id: str) -> str:
        citation = citations[chunk_id]
        place = citation["title"]
        if citation["section"] != UNKNOWN:
            section = citation["section"]
            place += f", {section}" if section.lower().startswith("appendix") else f", section {section}"
        return place + (" (superseded)" if citation["status"] == "superseded" else "")

    lines = [f"{claim['text']} [{'; '.join(map(source, claim['chunk_ids']))}]" for claim in answer.claims]
    if answer.missing:
        lines.append(missing_note(answer.missing, wording))
    return "\n".join(lines)


def answer_chain(
    search: Search,
    chunks_by_id: dict[str, dict],
    ask: Ask,
    settings: AnswerSettings = AnswerSettings(),
    find_by_splitting: FindBySplitting | None = None,
) -> Runnable[dict, Answer]:
    """The LangChain chain. Its input is `{"set": 1, "question": "..."}`."""
    if getattr(settings, "split", False) != (find_by_splitting is not None):
        raise ValueError("the split setting and what the chain was given don't match")

    def find_sections(request: dict) -> dict[str, Any]:
        started = time.perf_counter()
        if not request["question"].strip():
            raise AnswerError("the question is empty")
        split = None
        if find_by_splitting:
            split = find_by_splitting(search, request["set"], request["question"], settings.sections)
            found = split.results
        else:
            found = search(request["set"], request["question"], settings.sections)
        if not found:
            raise AnswerError("the search returned no sections")
        chunks = [chunks_by_id[chunk_id] for chunk_id, _ in found]
        return {**request, "started": started, "chunks": chunks, "split": split}

    def ask_model(state: dict) -> dict:
        messages = write_messages(state["question"], state["chunks"], settings.instructions)
        reply, usage = ask(messages, lambda reply: check_reply(reply, len(state["chunks"])))
        return {**state, "reply": reply, "usage": usage}

    def finish(state: dict) -> Answer:
        seconds = round(time.perf_counter() - state["started"], 2)
        usage = {**asdict(state["usage"]), "seconds": seconds}
        if state["split"]:
            details = state["split"].details
            for key in ("input_tokens", "output_tokens"):
                usage[key] += details[key]
            usage["cost_usd"] = round(usage["cost_usd"] + details["cost_usd"], 8)
            usage["split"] = details
        return build_answer(state["reply"], state["chunks"], usage)

    return RunnableLambda(find_sections) | RunnableLambda(ask_model) | RunnableLambda(finish)
