import asyncio
import logging
from datetime import date, datetime
from decimal import Decimal

import requests
from sqlalchemy import text

from data_builder.engine import get_app_engine, get_gis_engine
import repository.computed_variable_repository as variable_repo
import repository.geography_repository as geography_repo
from schemas.computed_variable import ComputedVariableTest

log = logging.getLogger(__name__)

CKAN_SQL_URL = (
    "https://catalog.dvrpc.org/api/3/action/datastore_search_sql"
)
STATEMENT_TIMEOUT = "15s"
MAX_TEST_VALUES = 100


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


def _run_sql_engine(engine, sql: str, params: dict | None = None):
    with engine.connect() as connection:
        trans = connection.begin()
        try:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            connection.exec_driver_sql(
                f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"
            )
            result = connection.execute(text(sql), params or {})
            rows = [dict(row._mapping) for row in result]
            trans.rollback()
            return rows
        except Exception:
            trans.rollback()
            raise


def _fetch_ckan(sql: str, params: dict | None = None):
    if params:
        raise ValueError("CKAN queries do not support per-geography parameters")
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


async def _run_query(definition: dict, params: dict | None = None):
    engine_name = definition["engine"]
    sql = _normalize_sql(definition["definition"])
    if engine_name == "internal":
        return await asyncio.to_thread(
            _run_sql_engine, get_app_engine(), sql, params
        )
    if engine_name == "gis":
        return await asyncio.to_thread(
            _run_sql_engine, get_gis_engine(), sql, params
        )
    if engine_name == "ckan":
        return await asyncio.to_thread(_fetch_ckan, sql, params)
    raise ValueError(f"Unsupported engine: {engine_name}")


def _extract_row(row: dict, expected_geoid: str | None = None):
    if "value" not in row:
        raise ValueError("Query must return a 'value' column")
    return {
        "geoid": expected_geoid,
        "value": _to_jsonable(row.get("value")),
        "moe": _to_jsonable(row.get("moe")) if "moe" in row else None,
    }


def _normalize_result(definition: dict, rows: list[dict], expected_geoid: str | None = None):
    scope = definition["scope_level"]
    run_mode = definition["run_mode"]

    if run_mode == "per_geography":
        if not rows:
            raise ValueError("Query returned no rows")
        return [_extract_row(rows[0], expected_geoid)]

    if scope == "global":
        if len(rows) != 1:
            raise ValueError(
                "Batch queries with global scope must return exactly one row"
            )
        return [_extract_row(rows[0], None)]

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
        values.append({
            "geoid": geoid,
            "value": _to_jsonable(row.get("value")),
            "moe": _to_jsonable(row.get("moe")) if "moe" in row else None,
        })
    return values


async def _execute_definition(definition: dict, test: bool = False, test_geoid: str | None = None):
    if definition["run_mode"] == "per_geography":
        if definition["scope_level"] == "global":
            raise ValueError(
                "Computed variables cannot use per_geography mode when scope is global"
            )
        if definition["engine"] == "ckan":
            raise ValueError("CKAN queries do not support per_geography mode")

        if test_geoid:
            geoids = [test_geoid]
        else:
            geoid_rows = await geography_repo.find_geoids_by_level(
                definition["scope_level"]
            )
            if not geoid_rows:
                raise ValueError(
                    f"No geographies found for scope {definition['scope_level']}"
                )
            if test:
                geoids = [geoid_rows[0]["geoid"]]
            else:
                geoids = [row["geoid"] for row in geoid_rows]

        values = []
        for geoid in geoids:
            rows = await _run_query(definition, {"geoid": geoid})
            values.extend(_normalize_result(definition, rows, geoid))
        return values

    rows = await _run_query(definition)
    return _normalize_result(definition, rows)


async def test_computed_variable(body: ComputedVariableTest):
    definition = body.model_dump(exclude={"geoid"})
    values = await _execute_definition(
        definition, test=True, test_geoid=body.geoid
    )
    count = len(values)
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
        await variable_repo.mark_refreshed(variable_id)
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
    county_geoid: str | None = None,
):
    rows = await variable_repo.find_values_with_scope()
    if not rows:
        return

    by_name: dict[str, list[dict]] = {}
    for row in rows:
        by_name.setdefault(row["name"], []).append(row)

    for name, entries in by_name.items():
        match = None
        for row in entries:
            scope = row["scope_level"]
            scope_geoid = row["geoid"]

            if scope == "global" and scope_geoid is None:
                match = row
                break
            if (
                scope == "municipality"
                and geo_level == "municipality"
                and scope_geoid == geoid
            ):
                match = row
                break
            if scope == "county":
                target_geoid = None
                if geo_level == "county":
                    target_geoid = geoid
                elif geo_level == "municipality":
                    target_geoid = county_geoid
                if target_geoid is not None and scope_geoid == target_geoid:
                    match = row
                    break
            if (
                scope == "region"
                and geo_level == "region"
                and scope_geoid == geoid
            ):
                match = row
                break

        if match is not None:
            profile[name] = {
                "value": match["value"],
                "moe": match["moe"],
            }
