from fastapi import APIRouter, Depends, HTTPException, status

from schemas.topic_block import TopicBlocksUpdate
from services.auth import require_admin
import services.topic_block as topic_block_service

router = APIRouter(prefix="/topic")


@router.get("/{topic_id}/blocks")
async def get_topic_blocks(topic_id: int):
    return await topic_block_service.get_topic_blocks(topic_id)


@router.put("/{topic_id}/blocks")
async def update_topic_blocks(
    topic_id: int,
    body: TopicBlocksUpdate,
    admin=Depends(require_admin),
):
    try:
        return await topic_block_service.update_topic_blocks(
            topic_id, body.blocks
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
