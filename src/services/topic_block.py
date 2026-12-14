import logging

from schemas.topic_block import TopicBlockInput
import repository.topic_block_repository as block_repo
import repository.content_repository as content_repo
import repository.topic_repository as topic_repo
import repository.viz_repository as viz_repo
import services.revalidate as revalidation_service

log = logging.getLogger(__name__)


def format_block(row):
    if row["block_type"] == "text":
        return {
            "id": row["id"],
            "topic_id": row["topic_id"],
            "sort_weight": row["sort_weight"],
            "type": "text",
            "width": row["width"],
            "content_id": row["content_id"],
            "content": {
                "id": row["content_id"],
                "file": row["file"] or "",
                "updated_at": row.get("updated_at"),
                "last_edited_by": row.get("last_edited_by"),
            },
        }
    return {
        "id": row["id"],
        "topic_id": row["topic_id"],
        "sort_weight": row["sort_weight"],
        "type": "viz",
        "width": row["width"],
        "viz_id": row["viz_id"],
    }


async def ensure_topic_blocks(topic_id: int):
    """Initialize blocks from legacy content/viz rows if a topic has none."""
    existing = await block_repo.find_by_topic(topic_id)
    if existing:
        return

    content_rows = await content_repo.find_by_topic_id_all(topic_id)
    viz_rows = await viz_repo.find_by_topic_id(topic_id)

    if not content_rows:
        content_res = await content_repo.create("", topic_id=topic_id)
        content_rows = [{"id": content_res[0]}]

    sort_weight = 0
    for content_row in content_rows:
        await block_repo.create(
            topic_id, sort_weight, "text", "full", content_id=content_row["id"]
        )
        sort_weight += 1

    for viz_row in viz_rows:
        await block_repo.create(
            topic_id, sort_weight, "viz", "full", viz_id=viz_row["id"]
        )
        sort_weight += 1


async def initialize_topic_blocks(topic_id: int, content_id: int):
    await block_repo.create(
        topic_id, 0, "text", "full", content_id=content_id
    )


async def get_topic_blocks(topic_id: int):
    topic = await topic_repo.find_one(topic_id)
    if not topic:
        return []
    await ensure_topic_blocks(topic_id)
    rows = await block_repo.find_by_topic(topic_id)
    return [format_block(row) for row in rows]


async def update_topic_blocks(topic_id: int, blocks: list[TopicBlockInput]):
    topic = await topic_repo.find_one(topic_id)
    if not topic:
        raise ValueError("Topic not found")

    existing = {
        row["id"]: row for row in await block_repo.find_by_topic(topic_id)
    }
    seen_content_ids: set[int] = set()
    seen_viz_ids: set[int] = set()
    prepared: list[dict] = []

    for block in blocks:
        existing_block = existing.get(block.id) if block.id is not None else None
        if block.id is not None and existing_block is None:
            raise ValueError(f"Block {block.id} does not belong to this topic")
        if existing_block is not None and existing_block["block_type"] != block.type:
            raise ValueError(f"Block {block.id} type cannot be changed")

        if block.type == "text":
            if block.content_id is not None:
                content_id = block.content_id
                content_row = await content_repo.find_one(content_id)
                if not content_row or content_row.get("topic_id") != topic_id:
                    raise ValueError(
                        f"Content {content_id} does not belong to this topic"
                    )
            elif existing_block is not None:
                content_id = existing_block["content_id"]
            else:
                content_id = None

            if content_id is not None:
                if content_id in seen_content_ids:
                    raise ValueError(
                        f"Content {content_id} is used by multiple blocks"
                    )
                seen_content_ids.add(content_id)

            prepared.append({
                "id": block.id,
                "block_type": "text",
                "width": block.width,
                "content_id": content_id,
                "viz_id": None,
            })
            continue

        if block.viz_id is None:
            raise ValueError("Viz blocks require a viz_id")
        if block.viz_id in seen_viz_ids:
            raise ValueError(
                f"Visualization {block.viz_id} is used by multiple blocks"
            )
        viz_row = await viz_repo.find_one_basic(block.viz_id)
        if not viz_row or viz_row.get("topic_id") != topic_id:
            raise ValueError(
                f"Visualization {block.viz_id} does not belong to this topic"
            )
        seen_viz_ids.add(block.viz_id)
        prepared.append({
            "id": block.id,
            "block_type": "viz",
            "width": block.width,
            "content_id": None,
            "viz_id": block.viz_id,
        })

    await block_repo.replace_layout(topic_id, prepared)
    revalidation_service.revalidate_all()
    rows = await block_repo.find_by_topic(topic_id)
    return [format_block(row) for row in rows]
