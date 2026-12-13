import time
import requests
 
from urllib.parse import urlparse, urljoin
from urllib.robotparser import RobotFileParser
 
 
class HttpClient:
 
    def __init__(self, config, start_url):
 
        self.config = config
        self.domain = urlparse(start_url).hostname
        self.session = requests.Session()
        self.session.headers.update(config["headers"])
        self.robots_cache = {}
        self.last_request = None
 
    def is_allowed_domain(self, url):
 
        parsed = urlparse(url)
        domain = parsed.hostname
 
        if parsed.scheme not in ("http", "https") or not domain:
            return False
 
        rules = self.config["domain_settings"]
 
        if domain == self.domain:
            return True
 
        if domain in rules["additional_domains"]:
            return True
 
        if rules["allow_subdomains"]:
            base = self.domain.removeprefix("www.")
 
            if domain == base or domain.endswith("." + base):
                return True
 
        return not rules["same_domain_only"]
 
    def request(self, url):
 
        for attempt in range(self.config["max_retries"] + 1):
 
            if self.last_request is not None:
 
                elapsed = time.monotonic() - self.last_request
 
                delay = self.config["request_delay"] - elapsed
 
                if delay > 0:
                    time.sleep(delay)
 
            self.last_request = time.monotonic()
 
            try:
                response = self.session.get(
                    url,
                    timeout=self.config["timeout"],
                    allow_redirects=False
                )
 
            except (requests.Timeout, requests.ConnectionError):
 
                if attempt == self.config["max_retries"]:
                    raise
 
                time.sleep(2 ** attempt)
                continue
 
            if response.status_code == 429:
                response.raise_for_status()
 
            if response.status_code >= 500:
 
                if attempt < self.config["max_retries"]:
                    response.close()
                    time.sleep(2 ** attempt)
                    continue
 
            return response
 
    def is_crawl_allowed(self, url):
 
        if not self.config["respect_robots_txt"]:
            raise PermissionError("Robots checking is required")
 
        robots_url = urljoin(url, "/robots.txt")
 
        if robots_url not in self.robots_cache:
 
            response = self.request(robots_url)
 
            robots = RobotFileParser()
            robots.set_url(robots_url)
 
            if response.status_code == 404:
                robots.allow_all = True
                robots.modified()
 
            else:
                response.raise_for_status()
 
                if response.status_code != 200:
                    raise PermissionError(
                        f"Cannot verify robots.txt: {robots_url}"
                    )
 
                robots.parse(response.text.splitlines())
 
            self.robots_cache[robots_url] = robots
 
        return self.robots_cache[robots_url].can_fetch(
            self.config["headers"]["User-Agent"],
            url
        )
 
    def fetch(self, url):
 
        visited = set()
 
        for _ in range(self.session.max_redirects + 1):
 
            if url in visited:
                raise ValueError("Redirect loop detected")
 
            visited.add(url)
 
            if not self.is_allowed_domain(url):
                raise PermissionError(f"Domain restricted: {url}")
 
            if not self.is_crawl_allowed(url):
                raise PermissionError(f"Crawling restricted: {url}")
 
            response = self.request(url)
 
            if response.is_redirect:
                url = urljoin(url, response.headers["Location"])
                response.close()
                continue
 
            response.raise_for_status()
 
            if "html" not in response.headers.get(
                "Content-Type", ""
            ).lower():
                raise ValueError(f"Not an HTML page: {url}")
 
            return response
 
        raise ValueError("Too many redirects")
 
    def close(self):
 
        self.session.close() 
