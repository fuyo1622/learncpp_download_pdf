from typing import Optional, Dict, List, Any, Tuple
import json
import os
import shutil
from enum import Enum
from pathlib import Path
import logging

class PageStatus(str, Enum):
    DISCOVERED = "discovered"
    DOWNLOADED = "downloaded"
    CLEANED = "cleaned"
    ERROR = "error"

class ChapterStatus(str, Enum):
    PENDING = "pending"
    MERGED = "merged"
    PDF_GENERATED = "pdf_generated"
    ERROR = "error"

class BookStatus(str, Enum):
    PENDING = "pending"
    MERGED = "merged"
    PDF_GENERATED = "pdf_generated"
    ERROR = "error"

class Manifest:
    """
    Manages the persistent state of the crawl centrally.
    Handles atomic saves to prevent corruption upon unexpected interruption.
    """
    def __init__(self, filepath: Path):
        self.filepath = Path(filepath)
        self.data: Dict[str, Any] = {"pages": {}, "chapters": {}, "book": {}, "metadata": {}}
        self.logger = logging.getLogger(__name__)
        self._load()

    def _load(self):
        if self.filepath.exists():
            try:
                with open(self.filepath, 'r', encoding='utf-8') as f:
                    self.data = json.load(f)
                    
                if "chapters" not in self.data:
                    self.data["chapters"] = {}
                if "pages" not in self.data:
                    self.data["pages"] = {}
                if "book" not in self.data:
                    self.data["book"] = {
                        "status": BookStatus.PENDING.value,
                        "merged_html_path": None,
                        "output_pdf_path": None,
                        "error_msg": None
                    }
                if "metadata" not in self.data:
                    self.data["metadata"] = {}
                    
            except json.JSONDecodeError as e:
                corrupt_path = self.filepath.with_suffix('.json.corrupt')
                shutil.copy2(self.filepath, corrupt_path)
                self.logger.error(f"Failed to parse manifest json. Preserved corrupt file at {corrupt_path}")
                raise RuntimeError(f"Manifest corruption detected in {self.filepath}: {e}")
        else:
            self.data = {
                "pages": {}, 
                "chapters": {}, 
                "book": {
                    "status": BookStatus.PENDING.value,
                    "merged_html_path": None,
                    "output_pdf_path": None,
                    "error_msg": None
                }, 
                "metadata": {}
            }

    def save(self):
        if self.filepath.parent:
            self.filepath.parent.mkdir(parents=True, exist_ok=True)
        
        temp_path = self.filepath.with_suffix('.tmp')
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, indent=4, ensure_ascii=False)
        
        os.replace(temp_path, self.filepath)

    def add_chapter(self, chapter_id: str, chapter_index: int, chapter_title: str):
        if chapter_id not in self.data["chapters"]:
            self.data["chapters"][chapter_id] = {
                "chapter_id": chapter_id,
                "chapter_index": chapter_index,
                "chapter_title": chapter_title,
                "ordered_lesson_urls": [],
                "status": ChapterStatus.PENDING.value,
                "merged_html_path": None,
                "output_pdf_path": None,
                "error_msg": None
            }
            self.save()
            
    def add_page(
        self, 
        url: str, 
        index: int, 
        source: str, 
        chapter_id: str = "",
        title: str = ""
    ):
        if url not in self.data["pages"]:
            self.data["pages"][url] = {
                "index": index,
                "chapter_id": chapter_id,
                "title": title,
                "canonical_url": url,
                "discovery_source": source,
                "status": PageStatus.DISCOVERED.value,
                "raw_html_path": None,
                "cleaned_html_path": None,
                "error_msg": None,
                "retry_count": 0,
                "content_hash": None
            }
            
            if chapter_id and chapter_id in self.data["chapters"]:
                if url not in self.data["chapters"][chapter_id]["ordered_lesson_urls"]:
                    self.data["chapters"][chapter_id]["ordered_lesson_urls"].append(url)
                    
            self.save()

    def update_page(self, url: str, **kwargs):
        if url in self.data["pages"]:
            page = self.data["pages"][url]
            for key, value in kwargs.items():
                if key == "status" and isinstance(value, PageStatus):
                    page[key] = value.value
                else:
                    page[key] = value
            self.save()

    def update_chapter(self, chapter_id: str, **kwargs):
        if chapter_id in self.data["chapters"]:
            chapter = self.data["chapters"][chapter_id]
            for key, value in kwargs.items():
                if key == "status" and isinstance(value, ChapterStatus):
                    chapter[key] = value.value
                else:
                    chapter[key] = value
            self.save()

    def update_book(self, **kwargs):
        for key, value in kwargs.items():
            if key == "status" and isinstance(value, BookStatus):
                self.data["book"][key] = value.value
            else:
                self.data["book"][key] = value
        self.save()

    def _get_sorted_chapters(self) -> List[Tuple[str, Dict]]:
        """Helpers determining explicitly the stable structural sorting of chapters directly."""
        return sorted(self.data["chapters"].items(), key=lambda item: item[1].get("chapter_index", 0))

    def get_pending_downloads(self) -> List[str]:
        return [url for url, info in sorted(self.data["pages"].items(), key=lambda item: item[1].get("index", 0))
                if info.get("status") in {PageStatus.DISCOVERED.value, PageStatus.ERROR.value}]

    def get_pending_cleaning(self) -> List[str]:
        return [url for url, info in sorted(self.data["pages"].items(), key=lambda item: item[1].get("index", 0))
                if info.get("status") == PageStatus.DOWNLOADED.value]

    def get_pending_merging(self) -> List[str]:
        ready_chapters = []
        for chapter_id, chapter_info in self._get_sorted_chapters():
            if chapter_info.get("status") in {ChapterStatus.PENDING.value, ChapterStatus.ERROR.value}:
                lesson_urls = chapter_info.get("ordered_lesson_urls", [])
                if lesson_urls:
                    all_cleaned = all(
                        self.data["pages"].get(url, {}).get("status") == PageStatus.CLEANED.value
                        for url in lesson_urls
                    )
                    if all_cleaned:
                        ready_chapters.append(chapter_id)
        return ready_chapters

    def get_pending_pdf_generation(self) -> List[str]:
        return [chapter_id for chapter_id, info in self._get_sorted_chapters()
                if info.get("status") == ChapterStatus.MERGED.value]

    def update_metadata(self, key: str, value: Any):
        self.data["metadata"][key] = value
        self.save()
