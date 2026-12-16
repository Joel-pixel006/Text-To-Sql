from typing import List
from pydantic import BaseModel, Field, ConfigDict


class ClarificationDecision(BaseModel):
    """Strict output contract for the Clarification Engine."""
    model_config = ConfigDict(extra="forbid")

    needs_clarification: bool = Field(
        description="True if the user's request is ambiguous, missing metrics/timeframes/filters, or has multiple valid interpretations."
    )
    ambiguity_reason: str = Field(
        description="Brief explanation of why the query is ambiguous (or 'Clear and unambiguous' if False)."
    )
    clarification_questions: List[str] = Field(
        description="1 to 3 concise, targeted follow-up questions with clear options if needs_clarification is True; otherwise empty list []."
    )


class SQLGenerationResult(BaseModel):
    """Strict output contract for the SQL Generator."""
    model_config = ConfigDict(extra="forbid")

    reasoning: str = Field(
        description="Step-by-step explanation of the tables joined, columns selected, and filters applied."
    )
    sql_query: str = Field(
        description="Valid, read-only PostgreSQL SELECT query answering the user's request."
    )