import mistune
import logging


import repository.content_repository as content_repo
import repository.topic_block_repository as topic_block_repo


from jinja.template import env
from jinja2 import meta

log = logging.getLogger(__name__)

sort_order = {
    'demographics-housing': 1,
    'economy': 2,
    'active-transportation': 3,
    'safety-health': 4,
    'freight': 5,
    'environment': 6,
    'transit': 7,
    'roadways': 8
}


content_category_map = {
    'demographics-housing': [],
    'economy': [],
    'active-transportation': [],
    'safety-health': [],
    'freight': [],
    'environment': [],
    'transit': [],
    'roadways': []
}

excluded_variables = {'geoid', 'state', 'county', 'mun_name'}


def get_template_variables(html_conversion):
    parsed = env.parse(html_conversion)
    variables = meta.find_undeclared_variables(parsed)
    return variables - excluded_variables


def populate_template(html_conversion, profile):
    template = env.from_string(html_conversion)
    rendered_html = template.render(profile)

    # try:
    #     rendered_html = template.render(profile)
    # except Exception as e:
    #     log.error("Failed to populate template:",  e)

    return rendered_html


def render_template_content(markdown, profile):
    html_conversion = mistune.html(markdown or '')
    return html_conversion, populate_template(html_conversion, profile)


async def build_content(geo_level, profile):
    content_tree = await content_repo.find_by_geo(geo_level)

    topic_ids = [
        topic['id']
        for content in content_tree
        for subcategory in content['subcategories']
        for topic in subcategory['topics']
    ]
    block_rows = await topic_block_repo.find_by_topic_ids_with_content(topic_ids)
    blocks_by_topic = {}
    for row in block_rows:
        blocks_by_topic.setdefault(row['topic_id'], []).append(row)

    for content in content_tree:
        _, populated_content = render_template_content(
            content['content'], profile
        )
        content['content'] = populated_content

        for subcategory in content['subcategories']:
            for topic in subcategory['topics']:
                rows = blocks_by_topic.get(topic['id'], [])
                if not rows:
                    # Fallback for topics without blocks (legacy data).
                    html_conversion, populated_content = render_template_content(
                        topic['content'], profile
                    )
                    topic['content'] = populated_content
                    topic['variables'] = get_template_variables(html_conversion)
                    continue

                blocks = []
                variables = set()
                first_text_html = None

                for row in rows:
                    if row['block_type'] == 'text':
                        text_html, populated_text = render_template_content(
                            row['file'], profile
                        )
                        if first_text_html is None:
                            first_text_html = populated_text
                        blocks.append({
                            'id': row['id'],
                            'type': 'text',
                            'width': row['width'],
                            'html': populated_text,
                        })
                        variables |= get_template_variables(text_html)
                    else:
                        blocks.append({
                            'id': row['id'],
                            'type': 'viz',
                            'width': row['width'],
                            'viz_id': row['viz_id'],
                        })

                topic['blocks'] = blocks
                topic['content'] = first_text_html or ''
                topic['variables'] = variables

    return content_tree


async def build_single_content(template: str, profile):
    _, populated_content = render_template_content(template, profile)
    return populated_content
