import logging
import re
from pathlib import Path
from bs4 import BeautifulSoup
from typing import Dict, List, Optional, Tuple
from urllib.parse import urldefrag, urljoin, urlparse

logger = logging.getLogger(__name__)

LEARNCPP_BASE_URL = "https://www.learncpp.com/"
IDREF_ATTRS = ("aria-labelledby", "aria-describedby", "headers")
SINGLE_IDREF_ATTRS = ("for",)

class Merger:
    """
    Combines cleaned lesson HTML files into consolidated chapter HTMLs,
    and chapter HTMLs into a master Book HTML structured for WeasyPrint.
    """
    
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.merged_dir = self.output_dir / "merged_html"
        self.merged_dir.mkdir(parents=True, exist_ok=True)

    def _normalize_title_separator(self, text: str) -> str:
        return re.sub(r"\s*(?:--|[-–—])\s*", " — ", " ".join((text or "").split()), count=1)

    def _chapter_number(self, chapter_id: str, chapter_title: str) -> Optional[str]:
        match = re.search(r"\bchapter\s+(\d+|[a-z])\b", chapter_title or "", re.I)
        if match:
            return match.group(1)
        match = re.search(r"chapter[_-](\d+)", chapter_id or "", re.I)
        return match.group(1) if match else None

    def _format_chapter_title(self, chapter_id: str, chapter_title: str) -> str:
        title = self._normalize_title_separator(chapter_title)
        if re.match(r"^\s*chapter\s+", title, re.I):
            return title
        chapter_number = self._chapter_number(chapter_id, title)
        return f"Chapter {chapter_number} — {title}" if chapter_number is not None else title

    def _extract_lesson_parts(self, title: str) -> Tuple[Optional[str], Optional[str], str]:
        normalized = self._normalize_title_separator(title)
        match = re.match(r"^\s*(\d+)\.(\d+|x)\s*(?:—\s*)?(.*)$", normalized, re.I)
        if not match:
            return None, None, normalized
        chapter_number, lesson_number, rest = match.groups()
        display = f"{chapter_number}.{lesson_number} — {rest.strip()}" if rest.strip() else f"{chapter_number}.{lesson_number}"
        return chapter_number, lesson_number, display

    def _slugify(self, value: str, fallback: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
        return slug or fallback

    def _lesson_namespace(self, title: str, source_url: str, fallback_index: int) -> str:
        chapter_number, lesson_number, _ = self._extract_lesson_parts(title)
        if chapter_number and lesson_number:
            return f"lesson-{chapter_number}-{lesson_number.lower()}"
        path = urlparse(source_url or "").path.rstrip("/")
        slug = Path(path).name if path else ""
        return f"lesson-{self._slugify(slug, str(fallback_index))}"

    def _normalize_lesson_key(self, href: str, base_url: str = LEARNCPP_BASE_URL) -> Optional[str]:
        if not href:
            return None
        absolute = urljoin(base_url or LEARNCPP_BASE_URL, href)
        parsed = urlparse(absolute)
        host = parsed.netloc.lower()
        if host and host not in {"learncpp.com", "www.learncpp.com"}:
            return None
        path = parsed.path.lower()
        if path.endswith(".html"):
            path = path[:-5]
        path = path.rstrip("/")
        if not path:
            return None
        return path

    def _same_document_fragment(self, href: str) -> Optional[str]:
        href_no_doc, fragment = urldefrag(href or "")
        return fragment if fragment and href_no_doc == "" else None

    def _namespace_lesson_ids(self, lesson_section, namespace: str) -> Dict[str, str]:
        id_map: Dict[str, str] = {}
        for tag in lesson_section.find_all(True):
            for attr in ("id", "name"):
                old_value = tag.get(attr)
                if old_value and old_value not in id_map:
                    id_map[old_value] = f"{namespace}__{old_value}"

        for tag in lesson_section.find_all(True):
            if tag.get("id") in id_map:
                tag["id"] = id_map[tag["id"]]
            if tag.get("name") in id_map:
                tag["name"] = id_map[tag["name"]]

        for tag in lesson_section.find_all(True):
            if tag.has_attr("href"):
                fragment = self._same_document_fragment(tag["href"])
                if fragment in id_map:
                    tag["href"] = f"#{id_map[fragment]}"
            for attr in IDREF_ATTRS:
                if tag.has_attr(attr):
                    tag[attr] = " ".join(id_map.get(token, token) for token in tag[attr].split())
            for attr in SINGLE_IDREF_ATTRS:
                if tag.has_attr(attr):
                    tag[attr] = id_map.get(tag[attr], tag[attr])

        for heading in lesson_section.find_all(re.compile("^h[1-6]$")):
            heading_id = heading.get("id")
            if not heading_id:
                continue
            for link in list(heading.find_all("a", href=True, recursive=False)):
                if link["href"] == f"#{heading_id}":
                    link.unwrap()

        return id_map

    def _lesson_tuple_parts(self, lesson, fallback_index: int):
        html_path = lesson[0]
        title = lesson[1] if len(lesson) > 1 else ""
        source_url = lesson[2] if len(lesson) > 2 else ""
        return html_path, title, source_url or str(html_path), fallback_index

    def _rewrite_included_links(self, root, source_base_url: str, lesson_map: Dict[str, str]) -> None:
        for link in root.find_all("a", href=True):
            href = link["href"]
            if href.startswith("#"):
                continue
            href_no_fragment, fragment = urldefrag(href)
            key = self._normalize_lesson_key(href_no_fragment, source_base_url)
            if key not in lesson_map:
                continue
            target_namespace = lesson_map[key]
            link["href"] = f"#{target_namespace}__{fragment}" if fragment else f"#{target_namespace}"

    def merge_chapter(self, chapter_id: str, chapter_title: str, ordered_lessons: List[Tuple], output_filename: str) -> Path:
        """
        Combines individual cleaned lesson HTML files into a single structured chapter.
        Injects lesson titles where needed and wraps each lesson in a <section>.
        """
        doc = BeautifulSoup(
            "<!DOCTYPE html><html><head><meta charset='utf-8'></head><body></body></html>", 
            "lxml"
        )
        
        display_chapter_title = self._format_chapter_title(chapter_id, chapter_title)
        chapter_wrapper = doc.new_tag("div", attrs={"class": "chapter-container", "id": chapter_id})
        
        h1 = doc.new_tag("h1")
        h1.string = display_chapter_title
        chapter_wrapper.append(h1)

        lesson_map: Dict[str, str] = {}
        for idx, lesson in enumerate(ordered_lessons, start=1):
            _, title, source_url, _ = self._lesson_tuple_parts(lesson, idx)
            namespace = self._lesson_namespace(title, source_url, idx)
            key = self._normalize_lesson_key(source_url)
            if key:
                lesson_map[key] = namespace
        
        for idx, lesson in enumerate(ordered_lessons, start=1):
            html_path, lesson_title, source_url, _ = self._lesson_tuple_parts(lesson, idx)
            if not html_path.exists():
                logger.warning(f"Missing lesson file during chapter merge: {html_path.absolute()}")
                continue
                
            with open(html_path, 'r', encoding='utf-8') as f:
                lesson_soup = BeautifulSoup(f.read(), 'lxml')
                
                lesson_container = lesson_soup.find('div', class_='lesson-container')
                search_root = lesson_container if lesson_container else lesson_soup.body

                h1 = search_root.find("h1") if search_root else None
                source_title = h1.get_text(separator=" ", strip=True) if h1 else lesson_title
                _, _, display_lesson_title = self._extract_lesson_parts(source_title or lesson_title)
                namespace = self._lesson_namespace(source_title or lesson_title, source_url, idx)
                
                first_heading = search_root.find(['h1', 'h2', 'h3']) if search_root else None
                inject_title = True
                
                if first_heading and display_lesson_title:
                    normalized_heading = ' '.join(first_heading.get_text(separator=' ', strip=True).split()).lower()
                    normalized_target = ' '.join(display_lesson_title.strip().split()).lower()
                    
                    if normalized_heading == normalized_target or self._normalize_title_separator(normalized_heading) == normalized_target:
                        inject_title = False
                        
                lesson_section = doc.new_tag("section", attrs={
                    "class": "lesson-section",
                    "id": namespace,
                    "data-source-url": source_url,
                    "data-lesson-anchor": namespace,
                    "data-lesson-title": display_lesson_title,
                })
                
                if inject_title and display_lesson_title:
                    h2 = doc.new_tag("h2", attrs={"class": "lesson-title"})
                    h2.string = display_lesson_title
                    lesson_section.append(h2)
                    
                if lesson_container:
                    for child in list(lesson_container.children):
                        lesson_section.append(child.extract())
                else:
                    if lesson_soup.body:
                        for child in list(lesson_soup.body.children):
                            lesson_section.append(child.extract())

                self._namespace_lesson_ids(lesson_section, namespace)
                self._rewrite_included_links(lesson_section, source_url, lesson_map)
                chapter_wrapper.append(lesson_section)
                            
        doc.body.append(chapter_wrapper)
        
        out_path = self.merged_dir / output_filename
        out_path.write_text(str(doc), encoding='utf-8')
        return out_path

    def merge_book(self, chapter_html_paths: List[Path], output_filename: str = "LearnCpp_Master.html") -> Path:
        """
        Synthesizes all successfully generated chapter HTMLs into a monolithic Book HTML.
        """
        doc = BeautifulSoup(
            "<!DOCTYPE html><html><head><meta charset='utf-8'><title>LearnCpp Book</title></head><body></body></html>", 
            "lxml"
        )
        lesson_map: Dict[str, str] = {}
        chapters = []
        for chapter_path in chapter_html_paths:
            if not chapter_path.exists():
                logger.warning(f"Missing chapter file during book merge: {chapter_path.absolute()}")
                continue
                
            with open(chapter_path, 'r', encoding='utf-8') as f:
                chapter_soup = BeautifulSoup(f.read(), 'lxml')
                container = chapter_soup.find('div', class_='chapter-container')
                if container:
                    extracted = container.extract()
                    chapters.append(extracted)
                    for lesson in extracted.find_all("section", class_="lesson-section"):
                        key = self._normalize_lesson_key(lesson.get("data-source-url", ""))
                        anchor = lesson.get("data-lesson-anchor") or lesson.get("id")
                        if key and anchor:
                            lesson_map[key] = anchor

        toc = doc.new_tag("nav", attrs={"class": "toc", "id": "table-of-contents"})
        toc_h1 = doc.new_tag("h1")
        toc_h1.string = "Table of Contents"
        toc.append(toc_h1)
        toc_list = doc.new_tag("ol", attrs={"class": "toc-chapters"})
        toc.append(toc_list)

        for chapter in chapters:
            chapter_heading = chapter.find("h1")
            chapter_item = doc.new_tag("li", attrs={"class": "toc-chapter"})
            chapter_link = doc.new_tag("a", href=f"#{chapter.get('id')}")
            chapter_link.string = chapter_heading.get_text(separator=" ", strip=True) if chapter_heading else chapter.get("id", "Chapter")
            chapter_item.append(chapter_link)
            lesson_list = doc.new_tag("ol", attrs={"class": "toc-lessons"})
            for lesson in chapter.find_all("section", class_="lesson-section", recursive=False):
                lesson_title = lesson.get("data-lesson-title")
                heading = lesson.find(["h1", "h2", "h3"])
                if not lesson_title and heading:
                    lesson_title = heading.get_text(separator=" ", strip=True)
                lesson_item = doc.new_tag("li", attrs={"class": "toc-lesson"})
                lesson_link = doc.new_tag("a", href=f"#{lesson.get('id')}")
                lesson_link.string = lesson_title or lesson.get("id", "Lesson")
                lesson_item.append(lesson_link)
                lesson_list.append(lesson_item)
            chapter_item.append(lesson_list)
            toc_list.append(chapter_item)

        doc.body.append(toc)
        for chapter in chapters:
            self._rewrite_included_links(chapter, LEARNCPP_BASE_URL, lesson_map)
            doc.body.append(chapter)
                    
        out_path = self.merged_dir / output_filename
        out_path.write_text(str(doc), encoding='utf-8')
        return out_path
