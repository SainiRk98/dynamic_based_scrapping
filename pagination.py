from urllib.parse import urljoin, urlparse, urldefrag, parse_qs
import re


def resolve_next_url(href, current_url):
    if not href or href.startswith(('#', 'javascript:')):
        return None
    url = urldefrag(urljoin(current_url, href))[0]
    if urlparse(url).scheme not in ('http', 'https') or urlparse(url).hostname != urlparse(current_url).hostname or url == current_url:
        return None
    return url


def get_next_page(soup, current_url, config):
    rules = config['pagination']
    main = soup.select_one('main, [role="main"]') or soup
    for selector in rules['next_selectors']:
        scope = soup if 'rel=' in selector else main
        for tag in scope.select(selector):
            if tag.get('aria-disabled') == 'true' or tag.has_attr('disabled'):
                continue
            url = resolve_next_url(tag.get('href'), current_url)
            if url:
                return url
    labels = {x.casefold() for x in rules['next_labels']}
    for a in main.select('a[href]'):
        if any(str(x).strip().casefold() in labels for x in (a.get_text(' ', strip=True), a.get('aria-label', ''), a.get('title', ''))):
            url = resolve_next_url(a.get('href'), current_url)
            if url:
                return url
    # Only use numbered links in recognizable pagination controls.
    parsed = urlparse(current_url)
    for group in main.select('.pagination, .nav-links, [class*="pagination"], nav[aria-label*="agination"]'):
        current = group.select_one('[aria-current="page"], .current, .active')
        if current and current.get_text(strip=True).isdigit():
            n = int(current.get_text(strip=True))
            for a in group.select('a[href]'):
                if a.get_text(strip=True) == str(n + 1):
                    url = resolve_next_url(a.get('href'), current_url)
                    if url:
                        return url
    return None


def has_dynamic_controls(soup):
    main = soup.select_one('main, [role="main"]') or soup
    for tag in main.select('button, a, [role="button"]'):
        label = ' '.join([tag.get_text(' ', strip=True), tag.get('aria-label', '')]).casefold()
        if re.search(r'\b(load more|show more|more results|next page)\b', label) and not tag.has_attr('disabled') and tag.get('aria-disabled') != 'true':
            if tag.name != 'a' or not tag.get('href') or tag['href'].startswith(('#', 'javascript:')):
                return True
    return False