import logging
from bs4 import BeautifulSoup, Tag
from crawler.url_utils import resolve_absolute_url

logger = logging.getLogger(__name__)

WHITELIST_TAGS = {
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'p', 'ul', 'ol', 'li', 'dl', 'dt', 'dd',
    'table', 'thead', 'tbody', 'tr', 'th', 'td',
    'pre', 'code', 'blockquote', 'img', 'br', 'hr',
    'span', 'a', 'strong', 'em', 'b', 'i', 'u', 's', 'sub', 'sup'
}

UNSAFE_TAGS = {
    'script', 'style', 'noscript', 'iframe', 'form', 'input', 'button', 'svg', 'canvas', 'video', 'audio', 'object', 'embed'
}

BLACKLIST_CLASSES = {
    'toc', 'nav', 'navigation', 'comments', 'social', 'share',
    'feedback', 'widget', 'sidebar', 'footer', 'next', 'previous',
    'site-header', 'site-footer', 'menu', 'reply', 'respond',
    'ezoic'
}

BLACKLIST_IDS = {
    'comments', 'respond', 'sidebar', 'footer', 'header', 'nav', 'toc', 'reply'
}

def is_blacklisted(elem) -> bool:
    if not isinstance(elem, Tag):
        return False
        
    attrs = getattr(elem, "attrs", None)
    if not isinstance(attrs, dict):
        return False
        
    classes = attrs.get('class', [])
    if isinstance(classes, str):
        classes = [classes]
    
    classes_set = {str(c).lower() for c in classes}
    if classes_set.intersection(BLACKLIST_CLASSES):
        return True
                
    el_id = str(attrs.get('id', '')).lower()
    if el_id in BLACKLIST_IDS:
        return True
            
    if elem.name in ['a', 'div', 'span']:
        text = elem.get_text(separator=' ', strip=True).lower()
        if 'previous lesson' in text or 'next lesson' in text:
            return True
        if elem.name != 'a' and 'table of contents' in text and len(text) < 30:
            return True
            
    return False

def clean_html(raw_html: str, base_url: str) -> str:
    soup = BeautifulSoup(raw_html, 'lxml')
    
    main_content = soup.find('div', class_='entry-content') or soup.find('article') or soup.body
    if not main_content:
        return ""
        
    cleaned_root = BeautifulSoup("<div class='lesson-container'></div>", "lxml").div
    
    for child in list(main_content.children):
        cleaned_root.append(child.extract())
    
    for node in list(cleaned_root.find_all(list(UNSAFE_TAGS))):
        node.decompose()

    for bad_node in list(cleaned_root.find_all(True)):
        if is_blacklisted(bad_node):
            bad_node.decompose()

    for node in list(cleaned_root.find_all(True)):
        if node.name not in WHITELIST_TAGS and node.name != 'div':
            node.unwrap()

    for tag in cleaned_root.find_all(['img', 'a']):
        if tag.name == 'img' and tag.has_attr('src'):
            tag['src'] = resolve_absolute_url(base_url, tag['src'])
            if tag.has_attr('srcset'):
                del tag['srcset']
        elif tag.name == 'a' and tag.has_attr('href'):
            tag['href'] = resolve_absolute_url(base_url, tag['href'])
            
    doc = BeautifulSoup(
        "<!DOCTYPE html><html><head><meta charset='utf-8'></head><body></body></html>", 
        "lxml"
    )
    doc.body.append(cleaned_root)
    return str(doc)
