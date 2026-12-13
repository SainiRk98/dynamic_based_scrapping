import re
from bs4 import BeautifulSoup


def normalize_text(text):
    return re.sub(r'\s+', ' ', text).strip()


def find_element(soup, selectors):
    for selector in selectors:
        element = soup.select_one(selector)
        if element is not None:
            return element
    return None


def collect_data(url, soup, config):
    title_element = find_element(soup, config['title_selectors'])
    title = normalize_text(title_element.get_text(' ', strip=True)) if title_element else ''
    content = find_element(soup, config['content_selectors'])
    if content is None:
        raise ValueError('Article content not found')
    # Work on a copy so later inspection does not lose original HTML.
    content = BeautifulSoup(str(content), 'html.parser')
    for selector in config['exclude_selectors']:
        for element in content.select(selector):
            if element.parent is not None:
                element.decompose()
    excluded = {s.casefold() for s in config['exclude_sections']}
    tags = config['extract_tags']
    paragraphs = []
    skip_level = None
    for element in content.find_all(tags):
        value = normalize_text(element.get_text(' ', strip=True))
        if not value:
            continue
        if re.fullmatch(r'h[1-6]', element.name):
            level = int(element.name[1])
            if skip_level is not None and level > skip_level:
                continue
            skip_level = None
            if value.casefold() in excluded:
                skip_level = level
                continue
        if skip_level is not None:
            continue
        if element.find_parent('li') is not None:
            continue
        if element.name == 'h1' and value == title:
            continue
        if paragraphs and paragraphs[-1] == value:
            continue
        paragraphs.append(value)
    text = config['text_separator'].join(paragraphs)
    if not text:
        raise ValueError('Extracted text is empty')
    return {'source': url, 'title': title, 'text': text}