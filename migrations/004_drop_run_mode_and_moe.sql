-- Computed variables are batch-only and no longer carry a margin of error.
-- Drop cached values for legacy per-geography definitions so incompatible
-- results are not served as batch values, and flag them for admin attention.

BEGIN;

UPDATE public.computed_variable
SET last_error = 'Per-geography mode was removed. Rewrite this definition as a batch query.'
WHERE run_mode = 'per_geography';

DELETE FROM public.computed_variable_value v
USING public.computed_variable cv
WHERE cv.id = v.variable_id
  AND cv.run_mode = 'per_geography';

ALTER TABLE public.computed_variable
    DROP COLUMN IF EXISTS run_mode;

ALTER TABLE public.computed_variable_value
    DROP COLUMN IF EXISTS moe;

COMMIT;
