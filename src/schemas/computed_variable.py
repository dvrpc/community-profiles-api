from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

EngineType = Literal["internal", "gis", "ckan"]
ScopeLevel = Literal["global", "region", "county", "municipality"]
ValueType = Literal["number", "string", "boolean", "json"]


class ComputedVariableBase(BaseModel):
    name: str = Field(
        ...,
        min_length=1,
        pattern=r"^[A-Za-z_][A-Za-z0-9_]*$",
        description="Template variable name (letters, numbers, underscores)",
    )
    description: Optional[str] = Field(None, description="Admin/template description")
    concept: Optional[str] = Field(None, description="Grouping concept")
    engine: EngineType = Field(
        "internal", description="Database/query engine used to execute the definition"
    )
    scope_level: ScopeLevel = Field(
        "global", description="Geography scope of the computed values"
    )
    definition: str = Field(..., min_length=1, description="SQL definition")
    value_type: ValueType = Field("json", description="Expected result type")
    last_edited_by: Optional[str] = Field(None, description="Last editor")


class ComputedVariableCreate(ComputedVariableBase):
    pass


class ComputedVariableTest(ComputedVariableBase):
    pass


class ComputedVariableValue(BaseModel):
    geoid: Optional[str] = None
    value: Any = None


class ComputedVariableTestResult(BaseModel):
    value: Any = None
    values: Optional[list[ComputedVariableValue]] = None
    count: int
    truncated: bool


class ComputedVariable(ComputedVariableBase):
    id: int
    last_error: Optional[str] = None
    last_updated: Optional[datetime] = None
