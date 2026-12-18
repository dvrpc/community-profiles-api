from repository.utils import fetch_many, fetch_one
import logging


log = logging.getLogger(__name__)


async def find_by_geoid(geoid: int):
    query = "SELECT * FROM geography WHERE geoid = %s;"
    return await fetch_one(query, (geoid,))


async def find_geoids_by_level(geo_level: str):
    conditions = {
        "region": "geoid = '1'",
        "county": "length(geoid) = 5",
        "municipality": "length(geoid) = 10",
    }
    condition = conditions.get(geo_level)
    if not condition:
        return []
    query = f"SELECT geoid FROM geography WHERE {condition} ORDER BY geoid;"
    return await fetch_many(query)
