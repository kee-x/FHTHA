from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, model_validator


class QueryPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    intent: Literal['analytical', 'restricted', 'unsupported', 'insufficient_information']
    proposed_sql: str | None = Field(max_length=30000)
    explanation: str = Field(max_length=1000, description='Brief operational approach, not private reasoning.')
    assumptions: list[str] = Field(max_length=12)
    output_format: Literal['scalar', 'text', 'table', 'time_series', 'comparison', 'ranked']
    limitations: list[str] = Field(max_length=12)

    @model_validator(mode='after')
    def require_query(self):
        if self.intent == 'analytical' and not self.proposed_sql:
            raise ValueError('An analytical plan requires SQL.')
        if any(len(text) > 500 for text in self.assumptions + self.limitations):
            raise ValueError('Plan annotations exceed the size limit.')
        return self


class AgentState(TypedDict, total=False):
    question: str
    as_of: str
    date_context: dict
    schema_context: dict
    business_context: dict
    intent: str
    assumptions: list[str]
    proposed_sql: str | None
    executed_sql: list[str]
    query_results: dict
    output_format: str
    answer: str
    retry_count: int
    llm_calls: int
    errors: list[dict]
    execution_path: list[str]
    timing_information: list[dict]
    feedback: str | None
    status: str
    sql_execution_time_ms: float
    query_events: list[dict]
