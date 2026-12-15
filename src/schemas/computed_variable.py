from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, model_validator

EngineType = Literal["internal", "gis", "ckan"]
ScopeLevel = Literal["global", "region", "county", "municipality"]
RunMode = Literal["batch", "per_geography"]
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
    run_mode: RunMode = Field(
        "batch", description="Whether the query returns many values or runs per geography"
    )
    definition: str = Field(..., min_length=1, description="SQL definition")
    value_type: ValueType = Field("json", description="Expected result type")
    last_edited_by: Optional[str] = Field(None, description="Last editor")

    @model_validator(mode="after")
    def validate_mode_combination(self):
        if self.scope_level == "global" and self.run_mode == "per_geography":
            raise ValueError(
                "Computed variables cannot use per_geography mode when scope is global"
            )
        if self.engine == "ckan" and self.run_mode == "per_geography":
            raise ValueError("CKAN queries do not support per_geography mode")
        return self


class ComputedVariableCreate(ComputedVariableBase):
    pass


class ComputedVariableTest(ComputedVariableBase):
    geoid: Optional[str] = Field(
        None, description="Optional geography context for testing a scoped query"
    )


class ComputedVariableValue(BaseModel):
    geoid: Optional[str] = None
    value: Any = None
    moe: Optional[float] = None


class ComputedVariableTestResult(BaseModel):
    values: list[ComputedVariableValue]
    count: int
    truncated: bool


class ComputedVariable(ComputedVariableBase):
    id: int
    last_error: Optional[str] = None
    last_updated: Optional[datetime] = None
