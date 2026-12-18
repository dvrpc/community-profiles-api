import asyncio
import logging
from datetime import date, datetime
from decimal import Decimal

import requests
from sqlalchemy import text

from data_builder.engine import get_app_engine, get_gis_engine
import repository.computed_variable_repository as variable_repo
from schemas.computed_variable import ComputedVariableTest

log = logging.getLogger(__name__)

CKAN_SQL_URL = (
    "https://catalog.dvrpc.org/api/3/action/datastore_search_sql"
)
STATEMENT_TIMEOUT = "15s"
MAX_TEST_VALUES = 100


async def reject_name_conflict(
    name: str,
    scope_level: str,
    exclude_id: int | None = None,
):
    existing = await variable_repo.find_by_name(name)
    conflicts = [
        row
        for row in existing
        if row["id"] != exclude_id
        and (
            scope_level == "global"
            or row["scope_level"] == "global"
            or row["scope_level"] == scope_level
        )
    ]
    if not conflicts:
        return

    if scope_level == "global":
        detail = (
            f"Computed variable '{name}' already exists; "
            "global variable names must be unique across all scopes"
        )
    elif any(row["scope_level"] == "global" for row in conflicts):
        detail = (
            f"Computed variable name '{name}' is reserved by a global variable"
        )
    else:
        detail = (
            f"Computed variable '{name}' already exists for {scope_level} scope"
        )
    raise ValueError(detail)


def _normalize_sql(sql: str) -> str:
    stripped = (sql or "").strip()
    if not stripped:
        raise ValueError("SQL definition is required")
    lowered = stripped.lower()
    if not (lowered.startswith("select") or lowered.startswith("with")):
        raise ValueError("Only SELECT or WITH queries are allowed")
    return stripped


def _to_jsonable(value):
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(item) for item in value]
    return value


def _run_sql_engine(engine, sql: str):
    with engine.connect() as connection:
        trans = connection.begin()
        try:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            connection.exec_driver_sql(
                f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"
            )
            result = connection.execute(text(sql))
            rows = [dict(row._mapping) for row in result]
            trans.rollback()
            return rows
        except Exception:
            trans.rollback()
            raise


def _fetch_ckan(sql: str):
    try:
        response = requests.get(
            CKAN_SQL_URL, params={"sql": sql}, timeout=30
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise ValueError(f"CKAN query failed: {exc}") from exc
    if not payload.get("success"):
        raise ValueError(
            f"CKAN query failed: {payload.get('error', 'unknown error')}"
        )
    return payload.get("result", {}).get("records", [])


async def _run_query(definition: dict):
    engine_name = definition["engine"]
    sql = _normalize_sql(definition["definition"])
    if engine_name == "internal":
        return await asyncio.to_thread(
            _run_sql_engine, get_app_engine(), sql
        )
    if engine_name == "gis":
        return await asyncio.to_thread(
            _run_sql_engine, get_gis_engine(), sql
        )
    if engine_name == "ckan":
        return await asyncio.to_thread(_fetch_ckan, sql)
    raise ValueError(f"Unsupported engine: {engine_name}")


def _extract_row(row: dict, geoid: str | None = None):
    if "value" not in row:
        raise ValueError("Query must return a 'value' column")
    extracted = {"value": _to_jsonable(row.get("value"))}
    if geoid is not None:
        extracted["geoid"] = geoid
    return extracted


def _normalize_result(definition: dict, rows: list[dict]):
    scope = definition["scope_level"]

    if scope in ("global", "region"):
        if len(rows) != 1:
            raise ValueError(
                "Batch queries with global or regional scope must return exactly one row"
            )
        return [_extract_row(rows[0])]

    values = []
    seen_geoids = set()
    for row in rows:
        if "geoid" not in row or "value" not in row:
            raise ValueError(
                "Scoped batch queries must return 'geoid' and 'value' columns"
            )
        geoid = row.get("geoid")
        if geoid is None:
            raise ValueError("Scoped batch queries must return a non-null geoid")
        geoid = str(geoid)
        if geoid in seen_geoids:
            raise ValueError(f"Query returned duplicate geoid {geoid}")
        seen_geoids.add(geoid)
        values.append(_extract_row(row, geoid))
    return values


async def _execute_definition(definition: dict):
    rows = await _run_query(definition)
    return _normalize_result(definition, rows)


async def test_computed_variable(body: ComputedVariableTest):
    definition = body.model_dump()
    values = await _execute_definition(definition)
    count = len(values)

    if definition["scope_level"] in ("global", "region"):
        return {
            "value": values[0]["value"],
            "count": count,
            "truncated": False,
        }

    return {
        "values": values[:MAX_TEST_VALUES],
        "count": count,
        "truncated": count > MAX_TEST_VALUES,
    }


async def refresh_variable(variable_id: int):
    definition = await variable_repo.find_one(variable_id)
    if not definition:
        raise ValueError("Computed variable not found")
    try:
        values = await _execute_definition(definition)
        await variable_repo.replace_values(variable_id, values)
    except Exception as exc:
        log.error(
            "Failed to refresh computed variable %s: %s",
            definition.get("name"),
            exc,
        )
        await variable_repo.set_error(variable_id, str(exc))
    return await variable_repo.find_one(variable_id)


async def refresh_all():
    variables = await variable_repo.find_all()
    for variable in variables:
        await refresh_variable(variable["id"])


async def merge_computed_variables(
    profile: dict,
    geo_level: str,
    geoid: str | None = None,
):
    rows = await variable_repo.find_values_for_scope(geo_level, geoid)
    for row in rows:
        profile[row["name"]] = row["value"]
