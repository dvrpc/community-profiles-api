from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

BlockWidth = Literal["full", "half"]
BlockType = Literal["text", "viz"]


class TopicBlockInput(BaseModel):
    id: Optional[int] = Field(None, description="Existing block ID")
    type: BlockType = Field(..., description="Block type")
    width: BlockWidth = Field("full", description="Block width")
    content_id: Optional[int] = Field(
        None, description="Content row ID for text blocks")
    viz_id: Optional[int] = Field(
        None, description="Visualization ID for viz blocks")

    @model_validator(mode="after")
    def validate_target(self):
        if self.type == "text" and self.viz_id is not None:
            raise ValueError("Text blocks cannot have a viz_id")
        if self.type == "viz" and self.content_id is not None:
            raise ValueError("Viz blocks cannot have a content_id")
        if self.type == "viz" and self.viz_id is None:
            raise ValueError("Viz blocks require a viz_id")
        return self


class TopicBlocksUpdate(BaseModel):
    blocks: list[TopicBlockInput] = Field(
        default_factory=list, description="Ordered topic blocks")
