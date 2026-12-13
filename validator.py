from langdetect import detect, DetectorFactory
from langdetect.lang_detect_exception import LangDetectException
 
 
DetectorFactory.seed = 0
 
 
def validate_record(record, config):
 
    rules = config["validation"]
 
    for field in rules["required_fields"]:
 
        value = record.get(field)
 
        if not isinstance(value, str) or not value.strip():
 
            return False, f"Missing or invalid field: {field}"
 
    text = record["text"]
 
    if len(text.strip()) < rules["min_text_length"]:
 
        return False, "Insufficient text content"
 
    language_rules = config["language_filter"]
 
    if language_rules["enabled"]:
 
        try:
 
            language = detect(text)
 
        except LangDetectException:
 
            return False, "Language detection failed"
 
        if language not in language_rules["allowed_languages"]:
 
            return False, f"Unsupported language: {language}"
 
    return True, "Validation successful"