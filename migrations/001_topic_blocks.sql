-- Topic blocks: ordered full/half width text and visualization blocks per topic.
-- Text blocks reference existing content rows so content history works unchanged.

BEGIN;

CREATE TABLE IF NOT EXISTS public.topic_block (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    topic_id integer NOT NULL REFERENCES public.topic(id) ON DELETE CASCADE,
    sort_weight integer NOT NULL DEFAULT 0,
    block_type text NOT NULL CHECK (block_type IN ('text', 'viz')),
    width text NOT NULL DEFAULT 'full' CHECK (width IN ('full', 'half')),
    content_id integer REFERENCES public.content(id) ON DELETE CASCADE,
    viz_id integer REFERENCES public.viz(id) ON DELETE CASCADE,
    CONSTRAINT topic_block_target_check CHECK (
        (block_type = 'text' AND content_id IS NOT NULL AND viz_id IS NULL)
        OR
        (block_type = 'viz' AND viz_id IS NOT NULL AND content_id IS NULL)
    ),
    CONSTRAINT topic_block_content_unique UNIQUE (content_id),
    CONSTRAINT topic_block_viz_unique UNIQUE (viz_id)
);

CREATE INDEX IF NOT EXISTS idx_topic_block_topic_order
    ON public.topic_block (topic_id, sort_weight);

-- Backfill existing topics: text content first, then visualizations in their
-- previous sort order. Existing content and viz rows are untouched.
WITH numbered_content AS (
    SELECT
        c.id,
        c.topic_id,
        row_number() OVER (PARTITION BY c.topic_id ORDER BY c.id) AS rn
    FROM public.content c
    WHERE c.topic_id IS NOT NULL
)
INSERT INTO public.topic_block (topic_id, sort_weight, block_type, width, content_id)
SELECT topic_id, rn - 1, 'text', 'full', id
FROM numbered_content
ON CONFLICT (content_id) DO NOTHING;

INSERT INTO public.topic_block (topic_id, sort_weight, block_type, width, viz_id)
SELECT
    v.topic_id,
    1000 + row_number() OVER (
        PARTITION BY v.topic_id
        ORDER BY v.sort_weight NULLS LAST, v.id
    ),
    'viz',
    'full',
    v.id
FROM public.viz v
WHERE v.topic_id IS NOT NULL
ON CONFLICT (viz_id) DO NOTHING;

COMMIT;
