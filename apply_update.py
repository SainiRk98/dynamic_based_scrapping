"""Run from the existing NASA project: python /path/to/apply_update.py"""
import json
import shutil
import py_compile
from pathlib import Path
from datetime import datetime

ROOT = Path.cwd()
SRC = Path(__file__).resolve().parent
FILES = ['main.py', 'crawler.py', 'page_classifier.py', 'pagination.py', 'collector.py', 'dynamic_browser.py']
config_path = ROOT / 'config/settings.json'
if not config_path.is_file() or not (ROOT / 'http_client.py').is_file():
    raise SystemExit('Run from ~/Projects/nasa_site_scrapping')
config = json.loads(config_path.read_text(encoding='utf-8'))
# Compile replacements before touching project.
for name in FILES:
    py_compile.compile(str(SRC / name), doraise=True)
backup = ROOT.parent / ('nasa_backup_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
backup.mkdir()
for path in ROOT.glob('*.py'):
    shutil.copy2(path, backup / path.name)
for name in ('config', 'input', 'output', 'checkpoints', 'logs', 'debug', 'requirements.txt'):
    path = ROOT / name
    if path.is_dir():
        shutil.copytree(path, backup / name)
    elif path.is_file():
        shutil.copy2(path, backup / name)

rules = config.setdefault('website_overrides', {}).setdefault('www.nasa.gov', {})
rules.update({
    'seed_paths': ['/news/'],
    'listing_paths': ['/news/', '/news/recently-published/', '/nasa-news-release-archive/', '/nasa-blogs/', '/news-release/'],
    'listing_path_patterns': [r'^/\d{4}-news-releases/?$', r'^/news-release/page/\d+/?$', r'^/blogs/[^/]+/?$', r'^/blogs/[^/]+/page/\d+/?$'],
    'section_path_patterns': [r'^/\d{4}-news-releases/?$', r'^/news/recently-published/?$', r'^/nasa-news-release-archive/?$', r'^/nasa-blogs/?$', r'^/news-release/page/\d+/?$', r'^/blogs/[^/]+/?$', r'^/blogs/[^/]+/page/\d+/?$'],
    'article_path_patterns': [r'^/(?:news-release|article)/[^/]+/?$', r'^/blogs/[^/]+/\d{4}/\d{2}/\d{2}/[^/]+/?$'],
    'section_order': [r'^/\d{4}-news-releases/?$', r'^/news/recently-published/?$', r'^/nasa-blogs/?$', r'^/nasa-news-release-archive/?$'],
    'nested_section_patterns': {r'^/nasa-news-release-archive/?$': [r'^/\d{4}-news-releases/?$'], r'^/nasa-blogs/?$': [r'^/blogs/[^/]+/?$']},
    'dynamic_listing_patterns': [r'^/\d{4}-news-releases/?$', r'^/news/recently-published/?$', r'^/blogs/[^/]+/?$'],
})
config['scrolling']['browser_enabled'] = True
config['output_file'] = 'output/collected_data.final.jsonl'
config['log_file'] = 'logs/execution.final.log'
config['checkpoint']['file'] = 'checkpoints/progress.final.json'
config['pagination']['next_selectors'] = list(dict.fromkeys(config['pagination']['next_selectors'] + ['a[aria-label="Next page"]', '.pagination a.next', '.nav-links a.next']))
# Preserve all original selectors; add more precise candidate article-body selectors first.
config['content_selectors'] = list(dict.fromkeys(['[itemprop="articleBody"]', 'main .entry-content', 'main .article-body', 'main article'] + config['content_selectors']))
config['exclude_selectors'] = list(dict.fromkeys(config['exclude_selectors'] + ['.breadcrumbs', '.related-content', '.hds-related-content', '.hds-topic-cards']))
for name in FILES:
    shutil.copy2(SRC / name, ROOT / name)
# Fix the existing robots parser's 404 handling without replacing its request policy.
http = ROOT / 'http_client.py'
text = http.read_text(encoding='utf-8')
if 'robots.allow_all = True' in text and 'robots.modified()' not in text:
    text = text.replace('robots.allow_all = True', 'robots.allow_all = True\n            robots.modified()')
    # Infer indentation from actual line rather than relying on pasted formatting.
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip() == 'robots.modified()':
            lines[i] = lines[i-1][:len(lines[i-1])-len(lines[i-1].lstrip())] + 'robots.modified()'
    http.write_text('\n'.join(lines) + '\n', encoding='utf-8')
config_path.write_text(json.dumps(config, indent=4, ensure_ascii=False) + '\n', encoding='utf-8')
for name in FILES + ['http_client.py']:
    py_compile.compile(str(ROOT / name), doraise=True)
print('Update installed. Syntax OK.')
print('Backup:', backup)
print('New output:', config['output_file'])
