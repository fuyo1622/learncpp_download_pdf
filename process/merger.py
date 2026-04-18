import logging
from pathlib import Path
from bs4 import BeautifulSoup
from typing import List, Tuple

logger = logging.getLogger(__name__)

class Merger:
    """
    Combines cleaned lesson HTML files into consolidated chapter HTMLs,
    and chapter HTMLs into a master Book HTML structured for WeasyPrint.
    """
    
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.merged_dir = self.output_dir / "merged_html"
        self.merged_dir.mkdir(parents=True, exist_ok=True)
        
    def merge_chapter(self, chapter_id: str, chapter_title: str, ordered_lessons: List[Tuple[Path, str]], output_filename: str) -> Path:
        """
        Combines individual cleaned lesson HTML files into a single structured chapter.
        Injects lesson titles where needed and wraps each lesson in a <section>.
        """
        doc = BeautifulSoup(
            "<!DOCTYPE html><html><head><meta charset='utf-8'></head><body></body></html>", 
            "lxml"
        )
        
        chapter_wrapper = doc.new_tag("div", attrs={"class": "chapter-container", "id": chapter_id})
        
        h1 = doc.new_tag("h1")
        h1.string = chapter_title
        chapter_wrapper.append(h1)
        
        for html_path, lesson_title in ordered_lessons:
            if not html_path.exists():
                logger.warning(f"Missing lesson file during chapter merge: {html_path.absolute()}")
                continue
                
            with open(html_path, 'r', encoding='utf-8') as f:
                lesson_soup = BeautifulSoup(f.read(), 'lxml')
                
                lesson_container = lesson_soup.find('div', class_='lesson-container')
                search_root = lesson_container if lesson_container else lesson_soup.body
                
                first_heading = search_root.find(['h1', 'h2', 'h3']) if search_root else None
                inject_title = True
                
                if first_heading and lesson_title:
                    normalized_heading = ' '.join(first_heading.get_text(separator=' ', strip=True).split()).lower()
                    normalized_target = ' '.join(lesson_title.strip().split()).lower()
                    
                    if normalized_heading == normalized_target:
                        inject_title = False
                        
                lesson_section = doc.new_tag("section", attrs={"class": "lesson-section"})
                
                if inject_title and lesson_title:
                    h2 = doc.new_tag("h2", attrs={"class": "lesson-title"})
                    h2.string = lesson_title
                    lesson_section.append(h2)
                    
                if lesson_container:
                    for child in list(lesson_container.children):
                        lesson_section.append(child.extract())
                else:
                    if lesson_soup.body:
                        for child in list(lesson_soup.body.children):
                            lesson_section.append(child.extract())
                            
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
        
        for chapter_path in chapter_html_paths:
            if not chapter_path.exists():
                logger.warning(f"Missing chapter file during book merge: {chapter_path.absolute()}")
                continue
                
            with open(chapter_path, 'r', encoding='utf-8') as f:
                chapter_soup = BeautifulSoup(f.read(), 'lxml')
                container = chapter_soup.find('div', class_='chapter-container')
                if container:
                    doc.body.append(container.extract())
                    
        out_path = self.merged_dir / output_filename
        out_path.write_text(str(doc), encoding='utf-8')
        return out_path
