"""Optional dynamic listing adapter; same-domain and robots checks apply to requests."""
import time
from bs4 import BeautifulSoup


class DynamicPaginationError(RuntimeError):
    pass


def dynamic_pages(url, client, config, discover):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise DynamicPaginationError('Install playwright and Chromium to render dynamic listings') from exc

    rules = config['scrolling']
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(user_agent=config['headers']['User-Agent'], service_workers='block')
        blocked = []
        fatal = []
        def route_request(route):
            request = route.request
            try:
                if request.resource_type in ('image', 'media', 'font'):
                    route.abort()
                    return
                if not client.is_allowed_domain(request.url):
                    # External resources remain blocked under the configured domain policy.
                    route.abort()
                    return
                if not client.is_crawl_allowed(request.url):
                    blocked.append(request.url)
                    route.abort()
                    return
                if request.method not in ('GET', 'HEAD'):
                    blocked.append(request.url)
                    route.abort()
                    return
                if client.last_request is not None:
                    delay = config['request_delay'] - (time.monotonic() - client.last_request)
                    if delay > 0:
                        time.sleep(delay)
                client.last_request = time.monotonic()
                # Do not follow redirects here: every destination is checked by the route handler.
                response = route.fetch(max_redirects=0, timeout=config['timeout'] * 1000)
                if response.status == 429:
                    fatal.append('HTTP 429: dynamic rendering stopped')
                    route.abort()
                    return
                route.fulfill(response=response)
            except Exception as exc:
                blocked.append(str(exc))
                try:
                    route.abort()
                except Exception:
                    pass
        context.route('**/*', route_request)
        page = context.new_page()
        timeout = config['timeout'] * 1000
        try:
            page.goto(url, wait_until="commit", timeout=90000)
            page.wait_for_selector("main", timeout=90000)
            page.wait_for_timeout(int(rules['wait_seconds'] * 1000)) 
            old = set()
            stagnant = 0
            for _ in range(rules['max_scroll_attempts']):
                if fatal:
                    raise DynamicPaginationError(fatal[0])
                if not client.is_allowed_domain(page.url):
                    raise DynamicPaginationError('Browser left configured domain')
                soup = BeautifulSoup(page.content(), 'html.parser')
                links = set(discover(soup, page.url))
                if links - old:
                    old.update(links)
                    stagnant = 0
                    yield page.url, soup
                else:
                    stagnant += 1
                controls = page.locator('main button, main a, main [role="button"]')
                action = None
                for i in range(controls.count()):
                    candidate = controls.nth(i)
                    try:
                        label = (candidate.get_attribute('aria-label') or candidate.inner_text(timeout=1000)).strip().casefold()
                        if label in ('load more', 'show more', 'more results', 'next', 'next page', '›', '»') and candidate.is_visible() and candidate.is_enabled() and candidate.get_attribute('aria-disabled') != 'true':
                            action = candidate
                            break
                    except Exception:
                        continue
                if stagnant >= rules['max_no_new_records']:
                    if action is not None:
                        raise DynamicPaginationError('Pagination control remains but no new links appeared')
                    # Blocked executable requests may hide additional results; report, not silently complete.
                    if blocked:
                        raise DynamicPaginationError('Dynamic coverage unverified: browser requests blocked by policy or network')
                    return
                if action is not None:
                    action.click(timeout=timeout)
                else:
                    page.evaluate('(step) => window.scrollBy(0, step)', rules['scroll_step'])
                page.wait_for_timeout(int(rules['wait_seconds'] * 1000))
            raise DynamicPaginationError('Maximum dynamic scroll attempts reached')
        finally:
            context.close()
            browser.close()
