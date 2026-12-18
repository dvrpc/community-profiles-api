import logging

from psycopg.types.json import Jsonb

from db.database import db
from repository.utils import execute_update, fetch_many, fetch_one

log = logging.getLogger(__name__)

FIELDS = (
    "id, name, description, concept, engine, scope_level, "
    "definition, value_type, last_error, last_updated, last_edited_by"
)


async def find_all():
    query = f"SELECT {FIELDS} FROM computed_variable ORDER BY name;"
    return await fetch_many(query)


async def find_one(id: int):
    query = f"SELECT {FIELDS} FROM computed_variable WHERE id = %s;"
    return await fetch_one(query, (id,))


async def find_by_name(name: str):
    query = f"SELECT {FIELDS} FROM computed_variable WHERE name = %s;"
    return await fetch_many(query, (name,))


async def create(variable: dict):
    query = f"""
        INSERT INTO computed_variable
            (name, description, concept, engine, scope_level,
             definition, value_type, last_edited_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING {FIELDS};
    """
    return await execute_update(query, (
        variable["name"],
        variable.get("description"),
        variable.get("concept"),
        variable["engine"],
        variable["scope_level"],
        variable["definition"],
        variable.get("value_type", "json"),
        variable.get("last_edited_by"),
    ))


async def update(id: int, variable: dict):
    query = f"""
        UPDATE computed_variable
        SET name = %s, description = %s, concept = %s, engine = %s,
            scope_level = %s, definition = %s,
            value_type = %s, last_edited_by = %s
        WHERE id = %s
        RETURNING {FIELDS};
    """
    return await execute_update(query, (
        variable["name"],
        variable.get("description"),
        variable.get("concept"),
        variable["engine"],
        variable["scope_level"],
        variable["definition"],
        variable.get("value_type", "json"),
        variable.get("last_edited_by"),
        id,
    ))


async def delete(id: int):
    query = "DELETE FROM computed_variable WHERE id = %s RETURNING id;"
    return await execute_update(query, (id,))


async def set_error(id: int, error: str | None):
    query = """
        UPDATE computed_variable
        SET last_error = %s
        WHERE id = %s
        RETURNING id;
    """
    return await execute_update(query, (error, id))


async def replace_values(variable_id: int, values: list[dict]):
    async with db.pool.connection() as conn:
        async with conn.transaction():
            async with conn.cursor() as cur:
                await cur.execute(
                    "DELETE FROM computed_variable_value WHERE variable_id = %s;",
                    (variable_id,),
                )
                if values:
                    await cur.executemany(
                        """
                        INSERT INTO computed_variable_value
                            (variable_id, geoid, value)
                        VALUES (%s, %s, %s);
                        """,
                        [
                            (
                                variable_id,
                                value.get("geoid"),
                                Jsonb(value.get("value")),
                            )
                            for value in values
                        ],
                    )
                await cur.execute(
                    """
                    UPDATE computed_variable
                    SET last_error = NULL, last_updated = now()
                    WHERE id = %s;
                    """,
                    (variable_id,),
                )


async def find_values_for_scope(geo_level: str, geoid: str | None):
    query = """
        SELECT
            cv.name,
            v.value
        FROM computed_variable cv
        JOIN computed_variable_value v ON v.variable_id = cv.id
        WHERE (cv.scope_level IN ('global', 'region') AND v.geoid IS NULL)
           OR (cv.scope_level = %s AND v.geoid = %s);
    """
    return await fetch_many(query, (geo_level, geoid))
