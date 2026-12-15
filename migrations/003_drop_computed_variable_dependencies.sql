-- Remove dependency tracking from computed variables. Computed variables are
-- now re-run whenever ACS, GIS, or CKAN data is rebuilt.

BEGIN;

ALTER TABLE public.computed_variable
    DROP COLUMN IF EXISTS depends_on;

COMMIT;
