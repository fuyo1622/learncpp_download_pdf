import time
import logging
from pathlib import Path
from typing import Optional
import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

logger = logging.getLogger(__name__)

class Scraper:
    def __init__(self, crawl_delay: float = 1.0, save_raw_html: bool = False, output_dir: Path = None):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "LearnCppOfflineBuilder/1.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        })
        self.timeout = 15.0
        self.crawl_delay = crawl_delay
        self.save_raw_html = save_raw_html
        
        self.output_dir = output_dir or Path("workspaces")
        self.raw_dir = self.output_dir / "raw_html"
        
        if self.save_raw_html:
            self.raw_dir.mkdir(parents=True, exist_ok=True)
            
    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=4, max=30),
        retry=retry_if_exception_type((requests.RequestException, requests.ConnectionError, requests.Timeout)),
        reraise=True
    )
    def _fetch(self, url: str) -> str:
        logger.debug(f"Fetching {url}")
        if self.crawl_delay > 0:
            time.sleep(self.crawl_delay)
            
        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        return resp.text

    def fetch_page(self, url: str) -> Optional[str]:
        """Fetches page HTML deterministically with backoff retries. Optionally persists raw DOM."""
        try:
            html_content = self._fetch(url)
            
            if self.save_raw_html:
                safe_name = url.replace("https://", "").replace("http://", "").replace("/", "_")
                if not safe_name:
                    safe_name = "index"
                if not safe_name.endswith(".html"):
                    safe_name += ".html"
                    
                raw_path = self.raw_dir / safe_name
                raw_path.write_text(html_content, encoding='utf-8')
                
            return html_content
            
        except Exception as e:
            logger.error(f"Failed to fetch {url}: {e.__class__.__name__} - {str(e)}")
            raise e
