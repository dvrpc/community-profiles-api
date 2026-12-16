-- Allow computed variable names to be reused across non-global scopes.
-- Names are unique per (name, scope_level), and a global computed variable
-- name is reserved across all scopes.

BEGIN;

ALTER TABLE public.computed_variable
    DROP CONSTRAINT IF EXISTS computed_variable_name_key;

DROP INDEX IF EXISTS public.computed_variable_name_key;

CREATE UNIQUE INDEX IF NOT EXISTS computed_variable_name_scope_key
    ON public.computed_variable (name, scope_level);

CREATE UNIQUE INDEX IF NOT EXISTS computed_variable_global_name_key
    ON public.computed_variable (name)
    WHERE scope_level = 'global';

CREATE OR REPLACE FUNCTION public.validate_computed_variable_name_scope()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.scope_level = 'global' THEN
        IF EXISTS (
            SELECT 1
            FROM public.computed_variable
            WHERE name = NEW.name
              AND id <> NEW.id
        ) THEN
            RAISE EXCEPTION
                'Global computed variable name "%" must be unique across all scopes',
                NEW.name;
        END IF;
    ELSE
        IF EXISTS (
            SELECT 1
            FROM public.computed_variable
            WHERE name = NEW.name
              AND scope_level = 'global'
              AND id <> NEW.id
        ) THEN
            RAISE EXCEPTION
                'Computed variable name "%" is reserved by a global computed variable',
                NEW.name;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_computed_variable_name_scope
    ON public.computed_variable;

CREATE TRIGGER trg_computed_variable_name_scope
BEFORE INSERT OR UPDATE ON public.computed_variable
FOR EACH ROW EXECUTE FUNCTION public.validate_computed_variable_name_scope();

COMMIT;
