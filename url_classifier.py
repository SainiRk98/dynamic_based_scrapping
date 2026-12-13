from urllib.parse import urlparse, parse_qs
import re
 
 
def classify_url(url, config):
 
    filters = config["url_filters"]
 
    parsed = urlparse(url)
    path = parsed.path.lower()
    query = parse_qs(parsed.query)
 
    path_keywords = set(re.split(r"[/_-]+", path))
 
    excluded_keywords = set(
        filters["excluded_path_keywords"]
    )
 
    excluded_extensions = tuple(
        filters["excluded_extensions"]
    )
 
    excluded_parameters = set(
        filters["excluded_query_parameters"]
    )
 
    if path.endswith(excluded_extensions):
        return "skip"
 
    if path_keywords.intersection(excluded_keywords):
        return "skip"
 
    if excluded_parameters.intersection(query):
        return "skip"
 
    if not path.strip("/"):
        return "homepage"
 
    return "candidate" 