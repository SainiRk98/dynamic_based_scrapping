import json
import logging
from pathlib import Path
from contextlib import closing
from crawler import crawl_site, CrawlLimitReached, CrawlIncomplete, normalize_url
from collector import collect_data
from validator import validate_record
from deduplicator import Deduplicator
from checkpoint import save_checkpoint
from file_handler import load_config, read_urls, open_jsonl, write_jsonl


def main():
    config = load_config('config/settings.json')
    # Reset previous run files
    for folder, patterns in {
        "output": ["*.json", "*.jsonl"],
        "logs": ["*.log"],
        "checkpoints": ["*.json"]
    }.items():
 
        for pattern in patterns:
            for file in Path(folder).glob(pattern):
                if file.is_file():
                    file.unlink()
    Path(config['log_file']).parent.mkdir(parents=True, exist_ok=True) 
    logging.basicConfig(filename=config['log_file'], level=logging.INFO,
                        format='%(asctime)s - %(levelname)s - %(message)s')
    dedup = Deduplicator(config)
    output = Path(config['output_file'])
    saved = duplicates = rejected = extraction_errors = 0
    last_source = None
    status = 'running'
    saved_urls = set()
    if output.exists():
        with output.open(encoding='utf-8') as file:
            for line in file:
                if not line.strip():
                    continue
                record = json.loads(line)
                dedup.mark_saved(record)
                saved_urls.add(normalize_url(record['source']))
                saved += 1
                last_source = record['source']
    config['_saved_urls'] = saved_urls
    initial = saved
    try:
        with open_jsonl(config['output_file']) as file:
            for url in read_urls(config['input_file'], config['url_column']):
                print(f'\nStarting website: {url}', flush=True)
                with closing(crawl_site(url, config)) as articles:
                    for article_url, soup in articles:
                        try:
                            record = collect_data(article_url, soup, config)
                        except ValueError as exc:
                            rejected += 1
                            extraction_errors += 1
                            logging.error('Extraction failed %s: %s', article_url, exc)
                            continue
                        valid, reason = validate_record(record, config)
                        if not valid:
                            rejected += 1
                            if not reason.startswith('Unsupported language:'):
                                extraction_errors += 1
                            logging.warning('Rejected %s: %s', article_url, reason)
                            continue
                        if dedup.is_duplicate(record):
                            duplicates += 1
                            continue
                        write_jsonl(record, file)
                        dedup.mark_saved(record)
                        saved_urls.add(normalize_url(article_url))
                        saved += 1
                        last_source = article_url
                        save_checkpoint(config, saved, last_source)
                        print(f'[{saved}] Saved: {record["title"]}', flush=True)
        status = 'finished_unverified' if not extraction_errors else 'incomplete'
    except CrawlLimitReached as exc:
        status = 'limit_reached'
        logging.warning('%s', exc)
        print(exc)
    except CrawlIncomplete as exc:
        status = 'incomplete'
        logging.warning('%s', exc)
        print(exc)
    except KeyboardInterrupt:
        status = 'interrupted'
    except Exception:
        status = 'failed'
        logging.exception('Pipeline failed')
        raise
    finally:
        save_checkpoint(config, saved, last_source, status)
        print(f'\n--- SUMMARY ---\nPreviously saved: {initial}\nNew records: {saved - initial}\nTotal records: {saved}\nDuplicates: {duplicates}\nRejected: {rejected}\nStatus: {status}\nOutput: {output}')


if __name__ == '__main__':
    main()