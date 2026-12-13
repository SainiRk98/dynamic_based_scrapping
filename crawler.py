import logging
import re
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qsl, urlencode
from bs4 import BeautifulSoup
from http_client import HttpClient
from page_classifier import classify_page, url_kind
from url_classifier import classify_url
from pagination import get_next_page, has_dynamic_controls
from dynamic_browser import dynamic_pages, DynamicPaginationError

logger = logging.getLogger(__name__)

class CrawlLimitReached(Exception):
    pass

class CrawlIncomplete(Exception):
    pass


def normalize_url(url):
    p = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in ('fbclid', 'gclid')]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip('/') + '/', urlencode(sorted(query)), ''))


def discover_links(soup, current_url, client, config, is_seed=False):
    main = soup.select_one('main, [role="main"]')
    if main is None:
        return []
    result = {}
    configured = urlsplit(current_url).hostname in config.get('website_overrides', {})
    for a in main.select(config['section_discovery']['link_selector']):
        href = a.get('href', '')
        if not href or href.startswith(('#', 'javascript:', 'mailto:')):
            continue
        url = urljoin(current_url, href)
        if not client.is_allowed_domain(url):
            continue
        url = normalize_url(url)
        if url == normalize_url(current_url) or classify_url(url, config) != 'candidate':
            continue
        if configured and url_kind(url, config) == 'unknown':
            continue
        result[url] = None
    return list(result)


def crawl_site(start_url, config):
    client = HttpClient(config, start_url)
    visited = set()
    total = 0
    failures = []
    rules = config.get('website_overrides', {}).get(urlsplit(start_url).hostname, {})

    def fetch(url):
        nonlocal total
        if total >= config['max_total_pages']:
            raise CrawlLimitReached('Maximum page limit reached; crawl incomplete')
        total += 1
        try:
            with client.fetch(url) as response:
                return normalize_url(response.url), BeautifulSoup(response.content, 'html.parser')
        except Exception as exc:
            if getattr(getattr(exc, 'response', None), 'status_code', None) == 429:
                raise CrawlIncomplete('HTTP 429: stopped to respect rate limit') from exc
            logger.error('Fetch failed %s: %s', url, exc)
            failures.append(url)
            return None, None

    def process_articles(articles):
        for article in articles:
            if article in visited or article in config.get('_saved_urls', set()):
                continue
            actual, article_soup = fetch(article)
            if article_soup is None:
                continue
            if actual in visited:
                visited.add(article)
                continue
            visited.update((article, actual))
            if classify_page(article_soup, config, actual) == 'article':
                yield actual, article_soup
            else:
                failures.append('Article classification failed: ' + article)

    def process(url, depth=0):
        if depth > config['max_crawl_depth']:
            failures.append('Depth limit: ' + url)
            return
        section = url
        page = 0
        fingerprints = set()
        nested = {}
        while url:
            url = normalize_url(url)
            if url in visited:
                break
            limit = config['pagination']['max_pages_per_section']
            if limit is not None and page >= limit:
                raise CrawlLimitReached('Section page limit reached: ' + section)
            final, soup = fetch(url)
            if soup is None:
                return
            if final in visited:
                visited.add(url)
                if page:
                    failures.append('Pagination redirected to visited page: ' + url)
                break
            visited.update((url, final))
            if classify_page(soup, config, final) == 'article':
                yield final, soup
                return
            if url_kind(final, config) == 'article':
                failures.append('Article classification failed: ' + final)
                return
            page += 1
            links = discover_links(soup, final, client, config)
            articles = [link for link in links if url_kind(link, config) == 'article']
            next_url = get_next_page(soup, final, config)
            if next_url:
                next_url = normalize_url(next_url)
            signature = tuple(sorted(articles))
            if signature and signature in fingerprints:
                failures.append('Repeated article page: ' + final)
                break
            fingerprints.add(signature)
            print(f'Page {page}: {len(articles)} article links | {final}', flush=True)
            logger.info('Page %s: %s', page, final)
            # Process every article on this page before advancing.
            yield from process_articles(articles)
            # Nested listing pages are only traversed if expressly allowed for this listing.
            nested_patterns = rules.get('nested_section_patterns', {})
            allowed = []
            for pattern, child_patterns in nested_patterns.items():
                if re.search(pattern, urlsplit(final).path):
                    allowed.extend(child_patterns)
            for link in links:
                if link != next_url and url_kind(link, config) == 'listing' and any(re.search(p, urlsplit(link).path) for p in allowed):
                    nested[link] = None
            dynamic_patterns = rules.get('dynamic_listing_patterns', [])
            needs_browser = not next_url and (has_dynamic_controls(soup) or any(re.search(p, urlsplit(final).path) for p in dynamic_patterns))
            if needs_browser:
                if config['scrolling'].get('browser_enabled', False):
                    try:
                        for dynamic_url, rendered in dynamic_pages(final, client, config, lambda s, u: discover_links(s, u, client, config)):
                            if limit is not None and page >= limit:
                                raise CrawlLimitReached('Section page limit reached: ' + section)
                            page += 1
                            print(f'Dynamic page {page}: {dynamic_url}', flush=True)
                            dynamic_articles = [link for link in discover_links(rendered, dynamic_url, client, config) if url_kind(link, config) == 'article']
                            yield from process_articles(dynamic_articles)
                    except DynamicPaginationError as exc:
                        failures.append(str(exc) + ': ' + final)
                else:
                    failures.append('Dynamic pagination not enabled: ' + final)
            if not articles and not nested and not next_url and not needs_browser:
                failures.append('No article links found: ' + final)
            if next_url and not client.is_allowed_domain(next_url):
                failures.append('Next page outside allowed domain: ' + next_url)
                break
            if next_url in visited:
                failures.append('Pagination cycle: ' + next_url)
                break
            url = next_url
        for child in nested:
            if child not in visited:
                yield from process(child, depth + 1)

    try:
        start = normalize_url(start_url)
        if url_kind(start, config) == 'article':
            if start not in config.get('_saved_urls', set()):
                yield from process(start)
            if failures:
                raise CrawlIncomplete('; '.join(failures[:8]))
            return
        final, soup = fetch(start)
        if soup is None:
            raise CrawlIncomplete('Seed could not be fetched')
        if classify_page(soup, config, final) == 'article':
            yield final, soup
            return
        links = discover_links(soup, final, client, config, True)
        sections = []
        # Discover section URLs from the actual seed HTML, in configured priority order.
        for pattern in rules.get('section_order', []) if urlsplit(final).path in rules.get('seed_paths', []) else []:
            for link in links:
                if re.search(pattern, urlsplit(link).path) and link not in sections:
                    sections.append(link)
        if not sections:
            # Direct listing seed: process it as the section.
            sections = [start]
        else:
            visited.update((start, final))
        for i, section in enumerate(sections, 1):
            print(f'\nSection {i}/{len(sections)}: {section}', flush=True)
            before = len(failures)
            yield from process(section)
            if len(failures) > before:
                raise CrawlIncomplete('; '.join(failures[:8]))
            print('Section traversal finished (coverage unverified): ' + section, flush=True)
    finally:
        client.close()
        logger.info('Total page fetch attempts: %s', total)