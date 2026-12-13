import hashlib
 
 
class Deduplicator:
 
    def __init__(self, config):
 
        self.rules = config["deduplication"]
 
        self.seen_urls = set()
        self.seen_hashes = set()
 
    def generate_hash(self, text):
 
        normalized_text = " ".join(text.split())
 
        algorithm = self.rules["hash_algorithm"]
 
        return hashlib.new(
            algorithm,
            normalized_text.encode("utf-8")
        ).hexdigest()
 
    def is_duplicate(self, record):
 
        if self.rules["url_based"]:
 
            if record["source"] in self.seen_urls:
                return True
 
        if self.rules["content_based"]:
 
            content_hash = self.generate_hash(
                record["text"]
            )
 
            if content_hash in self.seen_hashes:
                return True
 
        return False
 
    def mark_saved(self, record):
 
        if self.rules["url_based"]:
            self.seen_urls.add(record["source"])
 
        if self.rules["content_based"]:
 
            content_hash = self.generate_hash(
                record["text"]
            )
 
            self.seen_hashes.add(content_hash)