import logging
from urllib.parse import parse_qs, urljoin, urlparse, urlunparse
from bs4 import BeautifulSoup, Tag
from crawler.url_utils import resolve_absolute_url

logger = logging.getLogger(__name__)

WHITELIST_TAGS = {
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'p', 'ul', 'ol', 'li', 'dl', 'dt', 'dd',
    'table', 'thead', 'tbody', 'tr', 'th', 'td',
    'pre', 'code', 'blockquote', 'img', 'br', 'hr',
    'span', 'a', 'strong', 'em', 'b', 'i', 'u', 's', 'sub', 'sup',
    'details', 'summary'
}

UNSAFE_TAGS = {
    'script', 'style', 'noscript', 'form', 'input', 'button', 'svg',
    'canvas', 'video', 'audio', 'object', 'embed'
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

def _is_hidden_style(style: str) -> bool:
    normalized = style.replace(" ", "").lower()
    return "display:none" in normalized or "visibility:hidden" in normalized

def _strip_hidden_style(style: str) -> str:
    declarations = []
    for declaration in style.split(";"):
        if not declaration.strip() or ":" not in declaration:
            continue
        name, value = declaration.split(":", 1)
        pair = f"{name.strip().lower()}:{value.strip().lower().replace(' ', '')}"
        if pair in {"display:none", "visibility:hidden"}:
            continue
        declarations.append(declaration.strip())
    return "; ".join(declarations)

def _youtube_watch_url(src: str) -> str:
    parsed = urlparse(src)
    if "youtube.com" not in parsed.netloc.lower():
        return src
    if parsed.path.startswith("/embed/"):
        video_id = parsed.path.split("/", 2)[2].split("/")[0]
        if video_id:
            return f"https://www.youtube.com/watch?v={video_id}"
    if parsed.path == "/watch":
        video_id = parse_qs(parsed.query).get("v", [""])[0]
        if video_id:
            return f"https://www.youtube.com/watch?v={video_id}"
    return src

def _resolve_content_link(base_url: str, href: str) -> str:
    if not href or href.startswith("#"):
        return href
    absolute = urljoin(base_url, href)
    parsed = urlparse(absolute)
    host = parsed.netloc.lower()
    if host in {"learncpp.com", "www.learncpp.com"}:
        path = parsed.path[:-1] if parsed.path.endswith("/") and len(parsed.path) > 1 else parsed.path
        return urlunparse((parsed.scheme.lower(), host, path, "", "", parsed.fragment))
    return absolute

def _replace_iframes(cleaned_root: Tag, base_url: str) -> None:
    for iframe in list(cleaned_root.find_all("iframe")):
        src = iframe.get("src", "")
        absolute_src = _youtube_watch_url(resolve_absolute_url(base_url, src)) if src else ""
        placeholder = BeautifulSoup("", "lxml").new_tag("div", attrs={"class": "embedded-placeholder"})
        p = BeautifulSoup("", "lxml").new_tag("p")
        p.string = "Embedded interactive resource omitted in PDF."
        placeholder.append(p)
        if absolute_src:
            a = BeautifulSoup("", "lxml").new_tag("a", href=absolute_src)
            a.string = "Open original resource"
            placeholder.append(a)
        iframe.replace_with(placeholder)

def _normalize_lazy_images(cleaned_root: Tag, base_url: str) -> None:
    lazy_attrs = ("data-src", "data-original", "data-lazy-src", "data-srcset")
    for img in cleaned_root.find_all("img"):
        src = img.get("src", "").strip()
        if not src or src.startswith("data:"):
            for attr in lazy_attrs:
                candidate = img.get(attr, "").strip()
                if candidate:
                    img["src"] = candidate.split(",")[0].strip().split()[0]
                    break

        if img.has_attr("src"):
            img["src"] = resolve_absolute_url(base_url, img["src"])

        if img.has_attr("srcset"):
            entries = []
            for entry in img["srcset"].split(","):
                parts = entry.strip().split()
                if parts:
                    parts[0] = resolve_absolute_url(base_url, parts[0])
                    entries.append(" ".join(parts))
            if entries:
                img["srcset"] = ", ".join(entries)

        if img.has_attr("data-srcset") and not img.has_attr("srcset"):
            entries = []
            for entry in img["data-srcset"].split(","):
                parts = entry.strip().split()
                if parts:
                    parts[0] = resolve_absolute_url(base_url, parts[0])
                    entries.append(" ".join(parts))
            if entries:
                img["srcset"] = ", ".join(entries)

        if img.get("loading", "").lower() == "lazy":
            del img["loading"]

def _unhide_print_content(cleaned_root: Tag) -> None:
    for tag in cleaned_root.find_all(True):
        if tag.has_attr("hidden"):
            del tag["hidden"]
        if tag.get("aria-hidden", "").lower() == "true":
            del tag["aria-hidden"]
        if tag.has_attr("style") and _is_hidden_style(tag["style"]):
            style = _strip_hidden_style(tag["style"])
            if style:
                tag["style"] = style
            else:
                del tag["style"]

def _preserve_tab_panels(cleaned_root: Tag) -> None:
    labels_by_panel_id = {}
    for control in cleaned_root.find_all(attrs={"aria-controls": True}):
        panel_id = control.get("aria-controls")
        label = control.get_text(separator=" ", strip=True)
        if panel_id and label:
            labels_by_panel_id[panel_id] = label
    for control in cleaned_root.find_all("a", href=True):
        href = control.get("href", "")
        if href.startswith("#") and len(href) > 1:
            label = control.get_text(separator=" ", strip=True)
            if label:
                labels_by_panel_id[href[1:]] = label
    for panel in cleaned_root.find_all(attrs={"aria-labelledby": True}):
        panel_id = panel.get("id")
        tab = cleaned_root.find(id=panel.get("aria-labelledby"))
        label = tab.get_text(separator=" ", strip=True) if tab else ""
        if panel_id and label:
            labels_by_panel_id[panel_id] = label

    for panel_id, label in labels_by_panel_id.items():
        panel = cleaned_root.find(id=panel_id)
        if not panel:
            continue
        existing = panel.find_previous_sibling()
        if isinstance(existing, Tag) and "tab-panel-label" in existing.get("class", []):
            continue
        label_tag = BeautifulSoup("", "lxml").new_tag("p", attrs={"class": "tab-panel-label"})
        label_tag.string = label
        panel.insert_before(label_tag)

def _complex_code_block(code: Tag) -> bool:
    return any("\n" in span.get_text() for span in code.find_all("span"))

def _number_code_blocks(cleaned_root: Tag) -> None:
    for pre in cleaned_root.find_all("pre"):
        code = pre.find("code", recursive=False)
        if not code:
            continue
        text = code.get_text()
        if "\n" not in text:
            continue
        if _complex_code_block(code):
            logger.debug("Skipping complex code block with multi-line span during line numbering.")
            continue

        inner_html = code.decode_contents()
        lines = inner_html.split("\n")
        code.clear()
        pre_classes = pre.get("class", [])
        if isinstance(pre_classes, str):
            pre_classes = [pre_classes]
        if "numbered-code" not in pre_classes:
            pre_classes.append("numbered-code")
        pre["class"] = pre_classes

        for line_number, line_html in enumerate(lines, start=1):
            line_soup = BeautifulSoup("", "lxml")
            line = line_soup.new_tag("span", attrs={
                "class": "code-line",
                "data-line-number": str(line_number),
            })
            content = line_soup.new_tag("span", attrs={"class": "line-content"})
            fragment = BeautifulSoup(f"<span>{line_html}</span>", "lxml").span
            for child in list(fragment.contents):
                content.append(child.extract())
            line.append(content)
            code.append(line)
            if line_number != len(lines):
                code.append("\n")

def clean_html(raw_html: str, base_url: str) -> str:
    soup = BeautifulSoup(raw_html, 'lxml')

    for link in list(soup.find_all("link", rel=lambda value: value and "stylesheet" in value)):
        if link.get("media", "").lower() == "print":
            link.decompose()
    
    main_content = soup.find('div', class_='entry-content') or soup.find('article') or soup.body
    if not main_content:
        return ""
        
    cleaned_root = BeautifulSoup("<div class='lesson-container'></div>", "lxml").div
    
    for child in list(main_content.children):
        cleaned_root.append(child.extract())

    page_h1 = soup.find("h1", class_="entry-title") or soup.find("h1")
    if page_h1 and not cleaned_root.find("h1"):
        cleaned_root.insert(0, page_h1.extract())

    _replace_iframes(cleaned_root, base_url)
    _preserve_tab_panels(cleaned_root)
    
    for node in list(cleaned_root.find_all(list(UNSAFE_TAGS))):
        node.decompose()

    for bad_node in list(cleaned_root.find_all(True)):
        if is_blacklisted(bad_node):
            bad_node.decompose()

    for node in list(cleaned_root.find_all(True)):
        if node.name not in WHITELIST_TAGS and node.name != 'div':
            node.unwrap()

    for details in cleaned_root.find_all("details"):
        details["open"] = ""

    _unhide_print_content(cleaned_root)
    _normalize_lazy_images(cleaned_root, base_url)
    _number_code_blocks(cleaned_root)

    for tag in cleaned_root.find_all(['img', 'a']):
        if tag.name == 'a' and tag.has_attr('href'):
            tag['href'] = _resolve_content_link(base_url, tag['href'])
            
    doc = BeautifulSoup(
        "<!DOCTYPE html><html><head><meta charset='utf-8'></head><body></body></html>", 
        "lxml"
    )
    doc.body.append(cleaned_root)
    return str(doc)
