-- Computed (global/scoped) variables: admin-defined SQL whose results are
-- cached per geography context and exposed to content templates.

BEGIN;

CREATE TABLE IF NOT EXISTS public.computed_variable (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE,
    description text,
    concept text,
    engine text NOT NULL CHECK (engine IN ('internal', 'gis', 'ckan')),
    scope_level text NOT NULL CHECK (scope_level IN ('global', 'region', 'county', 'municipality')),
    run_mode text NOT NULL DEFAULT 'batch' CHECK (run_mode IN ('batch', 'per_geography')),
    definition text NOT NULL,
    value_type text NOT NULL DEFAULT 'json' CHECK (value_type IN ('number', 'string', 'boolean', 'json')),
    last_error text,
    last_updated timestamptz,
    last_edited_by text
);

CREATE TABLE IF NOT EXISTS public.computed_variable_value (
    variable_id integer NOT NULL REFERENCES public.computed_variable(id) ON DELETE CASCADE,
    geoid text,
    value jsonb,
    moe real,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS computed_variable_value_geoid_unique
    ON public.computed_variable_value (variable_id, geoid)
    WHERE geoid IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS computed_variable_value_global_unique
    ON public.computed_variable_value (variable_id)
    WHERE geoid IS NULL;

CREATE INDEX IF NOT EXISTS idx_computed_variable_value_geoid
    ON public.computed_variable_value (geoid);

COMMIT;
