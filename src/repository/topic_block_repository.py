import logging

from db.database import db
from repository.utils import execute_update, fetch_many

log = logging.getLogger(__name__)


async def find_by_topic(topic_id: int):
    query = """
        SELECT
            b.id,
            b.topic_id,
            b.sort_weight,
            b.block_type,
            b.width,
            b.content_id,
            b.viz_id,
            c.file,
            c.updated_at,
            c.last_edited_by
        FROM topic_block b
        LEFT JOIN content c ON c.id = b.content_id
        WHERE b.topic_id = %s
        ORDER BY b.sort_weight, b.id;
    """
    return await fetch_many(query, (topic_id,))


async def find_by_topic_ids_with_content(topic_ids: list[int]):
    if not topic_ids:
        return []
    query = """
        SELECT
            b.id,
            b.topic_id,
            b.sort_weight,
            b.block_type,
            b.width,
            b.content_id,
            b.viz_id,
            c.file
        FROM topic_block b
        LEFT JOIN content c ON c.id = b.content_id
        WHERE b.topic_id = ANY(%s)
        ORDER BY b.topic_id, b.sort_weight, b.id;
    """
    return await fetch_many(query, (topic_ids,))


async def create(
    topic_id: int,
    sort_weight: int,
    block_type: str,
    width: str,
    content_id: int | None = None,
    viz_id: int | None = None,
):
    query = """
        INSERT INTO topic_block
            (topic_id, sort_weight, block_type, width, content_id, viz_id)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id;
    """
    return await execute_update(
        query,
        (topic_id, sort_weight, block_type, width, content_id, viz_id),
    )


async def replace_layout(topic_id: int, blocks: list[dict]):
    """
    Replace a topic's block layout in one transaction. Text blocks without a
    content_id get a new content row. Removed text blocks delete their content
    rows (history rows remain with content_id set null by the existing FK).
    """
    async with db.pool.connection() as conn:
        async with conn.transaction():
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT id, block_type, content_id FROM topic_block WHERE topic_id = %s;",
                    (topic_id,),
                )
                existing = {
                    row[0]: {"block_type": row[1], "content_id": row[2]}
                    for row in await cur.fetchall()
                }

                kept_ids: list[int] = []
                removed_content_ids: list[int] = []

                for index, block in enumerate(blocks):
                    block_type = block["block_type"]
                    width = block["width"]
                    content_id = block.get("content_id")
                    viz_id = block.get("viz_id")

                    if block_type == "text":
                        viz_id = None
                        if content_id is None:
                            await cur.execute(
                                "INSERT INTO content (file, topic_id) VALUES ('', %s) RETURNING id;",
                                (topic_id,),
                            )
                            content_id = (await cur.fetchone())[0]
                    else:
                        content_id = None

                    existing_block = existing.get(block.get("id"))
                    if existing_block is not None:
                        block_id = block["id"]
                        await cur.execute(
                            """
                            UPDATE topic_block
                            SET sort_weight = %s, block_type = %s, width = %s,
                                content_id = %s, viz_id = %s
                            WHERE id = %s;
                            """,
                            (index, block_type, width, content_id, viz_id, block_id),
                        )
                    else:
                        await cur.execute(
                            """
                            INSERT INTO topic_block
                                (topic_id, sort_weight, block_type, width, content_id, viz_id)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            RETURNING id;
                            """,
                            (topic_id, index, block_type, width, content_id, viz_id),
                        )
                        block_id = (await cur.fetchone())[0]
                    kept_ids.append(block_id)

                for block_id, info in existing.items():
                    if block_id in kept_ids:
                        continue
                    if (
                        info["block_type"] == "text"
                        and info["content_id"] is not None
                    ):
                        removed_content_ids.append(info["content_id"])
                    await cur.execute(
                        "DELETE FROM topic_block WHERE id = %s;",
                        (block_id,),
                    )

                if removed_content_ids:
                    await cur.execute(
                        "DELETE FROM content WHERE id = ANY(%s);",
                        (removed_content_ids,),
                    )
