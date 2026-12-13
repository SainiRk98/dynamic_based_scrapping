import json
import re
from urllib.parse import urlparse


def normalize(value):
    return re.sub(r'\s+', ' ', str(value)).strip().casefold()


def get_schema_nodes(data):
    if isinstance(data, list):
        for item in data:
            yield from get_schema_nodes(item)
    elif isinstance(data, dict):
        yield data
        for key in ('@graph', 'mainEntity'):
            if key in data:
                yield from get_schema_nodes(data[key])


def url_kind(url, config):
    parsed = urlparse(url)
    rules = config.get('website_overrides', {}).get(parsed.hostname, {})
    path = parsed.path.rstrip('/') + '/'
    if path in {p.rstrip('/') + '/' for p in rules.get('listing_paths', [])}:
        return 'listing'
    if any(re.search(p, path) for p in rules.get('section_path_patterns', []) + rules.get('listing_path_patterns', [])):
        return 'listing'
    patterns = rules.get('article_path_patterns', [])
    if any(re.search(p, path) for p in patterns):
        return 'article'
    return 'unknown'


def classify_page(soup, config, url=''):
    kind = url_kind(url, config)
    if kind == 'listing':
        return kind
    main = soup.select_one('main, [role="main"]')
    if main is None:
        return 'unknown'
    heading = main.select_one('h1')
    paragraphs = [p.get_text(' ', strip=True) for p in main.select('p') if p.get_text(strip=True)]
    if not heading or not paragraphs:
        return 'unknown'
    previews = sum(p.endswith(('…', '...')) for p in paragraphs)
    if previews >= 3 and previews * 2 >= len(paragraphs):
        return 'listing'
    if kind == 'article':
        return 'article'
    # For configured websites, unknown paths must not become articles via generic metadata.
    if urlparse(url).hostname in config.get('website_overrides', {}):
        return 'unknown'
    rules = config['page_detection']
    types = {normalize(t) for t in rules['article_types']}
    for script in soup.select(rules['schema_selector']):
        try:
            nodes = list(get_schema_nodes(json.loads(script.get_text())))
        except (ValueError, TypeError):
            continue
        for node in nodes:
            node_types = node.get('@type', [])
            if isinstance(node_types, str):
                node_types = [node_types]
            if isinstance(node_types, list) and any(normalize(t) in types for t in node_types) and normalize(node.get('headline', '')) == normalize(heading.get_text(' ', strip=True)):
                return 'article'
    return 'unknown'