import logging
import shutil
from pathlib import Path
from typing import Optional, Dict, Any, List
import sys

from crawler.scraper import Scraper
from crawler.discover import Discoverer
from parser.cleaner import clean_html
from process.merger import Merger
from models.manifest import Manifest, PageStatus, ChapterStatus, BookStatus
from pdf_backend.weasyprint_impl import WeasyPrintGenerator

logger = logging.getLogger(__name__)

class Pipeline:
    def __init__(self, args):
        self.args = args
        self.output_dir = Path(args.output_dir)
        self.raw_dir = self.output_dir / "raw_html"
        self.cleaned_dir = self.output_dir / "cleaned_html"
        self.manifest_path = self.output_dir / "manifest.json"
        
        if self.args.clean:
            logger.info("Clean execution requested. Validating workspace safety.")
            resolved_out = self.output_dir.resolve()
            resolved_cwd = Path.cwd().resolve()
            
            if not str(resolved_out).startswith(str(resolved_cwd)):
                logger.error(f"Safety violation: Output directory '{resolved_out}' resolves outside the current working directory.")
                sys.exit(1)
                
            if resolved_out == resolved_cwd:
                logger.error("Safety violation: Refusing to blindly delete the current working directory.")
                sys.exit(1)
                
            if self.output_dir.is_absolute() and self.args.output_dir == str(self.output_dir):
                logger.error("Safety violation: Absolute paths are rejected for cleanup. Please use a relative directory.")
                sys.exit(1)
                
            if self.output_dir.exists():
                logger.info(f"Wiping workspace: {self.output_dir}")
                shutil.rmtree(self.output_dir)
                
        elif not self.args.resume and self.output_dir.exists() and any(self.output_dir.iterdir()):
            logger.error(f"Output directory '{self.output_dir}' already exists.")
            logger.error("Please use --resume to continue, or --clean to consciously wipe the directory and start fresh.")
            sys.exit(1)
                
        self.cleaned_dir.mkdir(parents=True, exist_ok=True)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        (self.output_dir / "output_pdfs" / "chapters").mkdir(parents=True, exist_ok=True)
        (self.output_dir / "output_pdfs" / "book").mkdir(parents=True, exist_ok=True)

        self.manifest = Manifest(self.manifest_path)
        self.scraper = Scraper(crawl_delay=args.delay, save_raw_html=False, output_dir=self.output_dir)
        self.discoverer = Discoverer(scraper=self.scraper, base_url=args.start_url)
        self.merger = Merger(output_dir=self.output_dir)
        
        css_path = Path(__file__).parent.parent / "templates" / "print.css"
        self.pdf_generator = WeasyPrintGenerator(config={
            "css_path": str(css_path.absolute())
        })

    def run(self):
        logger.info("Initializing Pipeline.")
        
        if not self.args.resume or (not self.manifest.get_pending_downloads() and not self.manifest.data["pages"]):
            self._phase_discovery()
            
        self._phase_download()
        self._phase_clean()
        self._phase_merge()
        
        if self.args.html_only:
            self._phase_pdf_combined(render_pdf=False)
        elif self.args.per_chapter_pdf:
            self._phase_pdf_chapters()
        else:
            self._phase_pdf_combined()
            
        logger.info("Pipeline execution finished.")

    def _phase_discovery(self):
        logger.info("PHASE: Discovery")
        links = self.discoverer.run_discovery()
        
        if self.args.smoke_test:
            links = links[:self.args.smoke_test]
            
        logger.info("Validating sequence via next/prev links.")
        links = self.discoverer.verify_and_repair_sequence(links)
        
        if self.args.smoke_test:
            links = links[:self.args.smoke_test]

        if self.args.max_pages and len(links) > self.args.max_pages:
            links = links[:self.args.max_pages]

        for item in links:
            self.manifest.add_chapter(
                chapter_id=item["chapter_id"],
                chapter_index=item["chapter_index"],
                chapter_title=item["chapter_title"]
            )
            self.manifest.add_page(
                url=item["url"],
                index=item["page_index"],
                source=item["source"],
                chapter_id=item["chapter_id"],
                title=item["title"]
            )
            
        self.manifest.update_metadata("total_discovered", len(links))
        logger.info(f"Discovery complete. Found {len(links)} lessons.")

    def _phase_download(self):
        logger.info("PHASE: Download")
        pending = self.manifest.get_pending_downloads()
        if not pending:
            logger.info("No pending downloads.")
            return

        for url in pending:
            try:
                html = self.scraper.fetch_page(url)
                if html:
                    safe_name = url.replace("https://", "").replace("http://", "").replace("/", "_")
                    if not safe_name:
                        safe_name = "index"
                    if not safe_name.endswith(".html"):
                        safe_name += ".html"
                    raw_path = self.raw_dir / safe_name
                    
                    raw_path.write_text(html, encoding='utf-8')
                    rel_path = raw_path.relative_to(self.output_dir).as_posix()
                    
                    self.manifest.update_page(
                        url,
                        status=PageStatus.DOWNLOADED,
                        raw_html_path=rel_path,
                        error_msg=None
                    )
                else:
                    self.manifest.update_page(url, status=PageStatus.ERROR, error_msg="HTML returned null")
            except Exception as e:
                logger.error(f"Exception downloading {url}: {e.__class__.__name__} - {str(e)}")
                self.manifest.update_page(url, status=PageStatus.ERROR, error_msg=f"{e.__class__.__name__}: {str(e)}")

    def _phase_clean(self):
        logger.info("PHASE: Clean")
        pending = self.manifest.get_pending_cleaning()
        if not pending:
            logger.info("No pages pending cleaning.")
            return

        for url in pending:
            try:
                page_info = self.manifest.data["pages"][url]
                raw_path_str = page_info.get("raw_html_path")
                if not raw_path_str:
                    logger.error(f"Missing HTML path relative map for {url}")
                    self.manifest.update_page(url, status=PageStatus.ERROR, error_msg="Relative path map broken")
                    continue
                    
                raw_path = self.output_dir / raw_path_str
                if not raw_path.exists():
                    logger.error(f"Raw HTML missing on disk for {url}")
                    self.manifest.update_page(url, status=PageStatus.ERROR, error_msg="Disk file missing")
                    continue

                raw_html = raw_path.read_text(encoding='utf-8')
                cleaned_html = clean_html(raw_html, base_url=url)
                
                safe_name = raw_path.name
                cleaned_path = self.cleaned_dir / safe_name
                cleaned_path.write_text(cleaned_html, encoding='utf-8')
                rel_path = cleaned_path.relative_to(self.output_dir).as_posix()
                
                self.manifest.update_page(
                    url,
                    status=PageStatus.CLEANED,
                    cleaned_html_path=rel_path,
                    error_msg=None
                )
            except Exception as e:
                logger.error(f"Exception cleaning {url}: {e.__class__.__name__} - {str(e)}")
                self.manifest.update_page(url, status=PageStatus.ERROR, error_msg=f"{e.__class__.__name__}: {str(e)}")

    def _phase_merge(self):
        logger.info("PHASE: Merge")
        ready_chapters = self.manifest.get_pending_merging()
        if not ready_chapters:
            logger.info("No chapters ready for merging.")
            return

        for chapter_id in ready_chapters:
            try:
                chapter_info = self.manifest.data["chapters"][chapter_id]
                chapter_title = chapter_info["chapter_title"]
                
                ordered_lessons = []
                for url in chapter_info["ordered_lesson_urls"]:
                    page_info = self.manifest.data["pages"][url]
                    c_path_str = page_info.get("cleaned_html_path")
                    if c_path_str:
                        c_path = self.output_dir / c_path_str
                        ordered_lessons.append((c_path, page_info.get("title", ""), url))
                
                output_filename = f"{chapter_id}.html"
                merged_path = self.merger.merge_chapter(
                    chapter_id, 
                    chapter_title, 
                    ordered_lessons, 
                    output_filename
                )
                rel_path = merged_path.relative_to(self.output_dir).as_posix()
                
                self.manifest.update_chapter(
                    chapter_id,
                    status=ChapterStatus.MERGED,
                    merged_html_path=rel_path,
                    error_msg=None
                )
            except Exception as e:
                logger.error(f"Exception merging chapter {chapter_id}: {e.__class__.__name__} - {str(e)}")
                self.manifest.update_chapter(chapter_id, status=ChapterStatus.ERROR, error_msg=f"{e.__class__.__name__}: {str(e)}")

    def _phase_pdf_chapters(self):
        logger.info("PHASE: PDF Generation (Per Chapter)")
        ready_chapters = self.manifest.get_pending_pdf_generation()
        if not ready_chapters:
            logger.info("No chapters ready for PDF generation.")
            return

        for chapter_id in ready_chapters:
            try:
                chapter_info = self.manifest.data["chapters"][chapter_id]
                merged_path_str = chapter_info.get("merged_html_path")
                if not merged_path_str:
                    continue
                    
                merged_path = self.output_dir / merged_path_str
                pdf_path = self.output_dir / "output_pdfs" / "chapters" / f"{chapter_id}.pdf"
                
                logger.info(f"Rendering: {pdf_path.name}")
                result_path = self.pdf_generator.generate_pdf(merged_path, pdf_path)
                rel_path = result_path.relative_to(self.output_dir).as_posix()
                
                self.manifest.update_chapter(
                    chapter_id,
                    status=ChapterStatus.PDF_GENERATED,
                    output_pdf_path=rel_path,
                    error_msg=None
                )
            except Exception as e:
                logger.error(f"Exception rendering PDF for chapter {chapter_id}: {e.__class__.__name__} - {str(e)}")
                self.manifest.update_chapter(chapter_id, status=ChapterStatus.ERROR, error_msg=f"{e.__class__.__name__}: {str(e)}")

    def _phase_pdf_combined(self, render_pdf: bool = True):
        logger.info("PHASE: PDF Generation (Combined Book)" if render_pdf else "PHASE: HTML Merge (Combined Book)")
        book_status = self.manifest.data["book"].get("status")
        if render_pdf and book_status in [BookStatus.PDF_GENERATED.value]:
            logger.info("Combined book PDF already generated.")
            return
            
        all_merged = True
        for chapter_id, chapter_info in self.manifest.data["chapters"].items():
            if chapter_info.get("status") not in [ChapterStatus.MERGED.value, ChapterStatus.PDF_GENERATED.value]:
                all_merged = False
                break
                
        if not all_merged:
            logger.info("Waiting for all chapters to be processed before generating combined PDF.")
            return
            
        try:
            logger.info("Merging book HTML...")
            ordered_chapters = self.manifest._get_sorted_chapters()
            chapter_paths = []
            for ch_id, ch_info in ordered_chapters:
                p_str = ch_info.get("merged_html_path")
                if p_str:
                    chapter_paths.append(self.output_dir / p_str)
                    
            master_html_path = self.merger.merge_book(chapter_paths, "LearnCpp_Master.html")
            rel_master_html_path = master_html_path.relative_to(self.output_dir).as_posix()
            
            self.manifest.update_book(
                status=BookStatus.MERGED,
                merged_html_path=rel_master_html_path,
                error_msg=None
            )

            if not render_pdf:
                logger.info(f"HTML-only mode complete: {master_html_path}")
                return
            
            logger.info("Rendering Master Book PDF via Weasyprint (This may use significant RAM)...")
            master_pdf_path = self.output_dir / "output_pdfs" / "book" / self.args.pdf_name
            result_path = self.pdf_generator.generate_pdf(master_html_path, master_pdf_path)
            rel_pdf_path = result_path.relative_to(self.output_dir).as_posix()
            
            self.manifest.update_book(
                status=BookStatus.PDF_GENERATED,
                output_pdf_path=rel_pdf_path,
                error_msg=None
            )
            logger.info(f"Book PDF generation complete: {result_path}")
        except Exception as e:
            logger.error(f"Exception building combined Book PDF: {e.__class__.__name__} - {str(e)}")
            self.manifest.update_book(status=BookStatus.ERROR, error_msg=f"{e.__class__.__name__}: {str(e)}")
