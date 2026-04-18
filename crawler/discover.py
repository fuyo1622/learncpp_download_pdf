import logging
from bs4 import BeautifulSoup
from typing import List, Dict, Set
from .scraper import Scraper
from .url_utils import is_valid_tutorial_link, resolve_absolute_url

class Discoverer:
    def __init__(self, scraper: Scraper, base_url: str = "https://www.learncpp.com/"):
        self.scraper = scraper
        self.base_url = base_url
        self.logger = logging.getLogger(__name__)

    def run_discovery(self) -> List[Dict]:
        """
        Extracts chapter boundaries and lesson links from the homepage.
        """
        html = self.scraper.fetch_page(self.base_url)
        if not html:
            self.logger.error("Failed to fetch the homepage for discovery.")
            return []

        soup = BeautifulSoup(html, 'lxml')
        
        main_content = soup.find('div', class_='entry-content')
        if not main_content:
            main_content = soup.find('main') or soup.find('article') or soup.body
            
        for noise in main_content.find_all(['aside', 'div'], class_=['sidebar', 'widget', 'comments', 'footer']):
            noise.decompose()
        
        discovered_links = []
        seen_urls: Set[str] = set()
        
        chapter_index = -1 
        chapter_id = "chapter_intro"
        chapter_title = "Welcome"
        page_index = 0
        
        for elem in main_content.find_all(['h2', 'h3', 'a', 'strong']):
            if elem.name in ['h2', 'h3'] or (elem.name == 'strong' and getattr(elem.parent, 'name', '') in ['p', 'div']):
                text = elem.get_text(separator=" ", strip=True)
                c_low = text.lower()
                
                if c_low.startswith('chapter') or c_low.startswith('appendix') or 'introduction' in c_low or 'standard library' in c_low:
                    if text != chapter_title:
                        if c_low.startswith('chapter 0'):
                            chapter_index = 0
                        elif c_low.startswith('chapter 1 '):
                            chapter_index = 1
                        else:
                            chapter_index += 1
                            
                        chapter_id = f"chapter_{chapter_index}"
                        chapter_title = text
            elif elem.name == 'a':
                href = elem.get('href')
                if not href:
                    continue
                
                norm_url = resolve_absolute_url(self.base_url, href)
                
                if is_valid_tutorial_link(norm_url) and norm_url not in seen_urls:
                    seen_urls.add(norm_url)
                    
                    discovered_links.append({
                        "url": norm_url,
                        "page_index": page_index,
                        "chapter_index": chapter_index if chapter_index != -1 else 0,
                        "chapter_id": chapter_id if chapter_index != -1 else "chapter_0",
                        "chapter_title": chapter_title,
                        "title": elem.get_text(strip=True),
                        "source": "homepage"
                    })
                    page_index += 1
                    
        return discovered_links

    def verify_and_repair_sequence(self, discovered_links: List[Dict]) -> List[Dict]:
        """
        Cross-checks homepage sequence by following 'Next lesson' links.
        Fills any gaps found between lessons safely.
        """
        if not discovered_links:
            return []
            
        seen_urls = {item["url"] for item in discovered_links}
        repaired_sequence = []
        
        current_page_idx = 0
        
        for i in range(len(discovered_links)):
            current_item = discovered_links[i].copy()
            current_item["page_index"] = current_page_idx
            repaired_sequence.append(current_item)
            current_page_idx += 1
            
            target_next = discovered_links[i + 1] if i + 1 < len(discovered_links) else None
            
            current_html = self.scraper.fetch_page(current_item["url"])
            if not current_html:
                continue
                
            soup = BeautifulSoup(current_html, 'lxml')
            next_url = None
            
            for a in soup.find_all('a'):
                text = a.get_text(separator=' ', strip=True).lower()
                if 'next lesson' in text:
                    href = a.get('href')
                    if href:
                        next_url = resolve_absolute_url(current_item["url"], href)
                    break
            
            while next_url and is_valid_tutorial_link(next_url) and next_url not in seen_urls:
                if target_next and next_url == target_next["url"]:
                    break
                    
                seen_urls.add(next_url)
                
                if target_next:
                    target_ch_idx = target_next["chapter_index"]
                    target_ch_id = target_next["chapter_id"]
                    target_ch_title = target_next["chapter_title"]
                else:
                    self.logger.warning(f"Stopping fallback recovery at {next_url}: successor chapter is unknown.")
                    break
                    
                self.logger.info(f"Filling gap: inserted recovered link {next_url}")
                
                recovery_item = {
                    "url": next_url,
                    "page_index": current_page_idx,
                    "chapter_index": target_ch_idx,
                    "chapter_id": target_ch_id,
                    "chapter_title": target_ch_title,
                    "title": "Recovered Lesson",
                    "source": "fallback"
                }
                
                repaired_sequence.append(recovery_item)
                current_page_idx += 1
                
                next_html = self.scraper.fetch_page(next_url)
                next_url = None
                if next_html:
                    rec_soup = BeautifulSoup(next_html, 'lxml')
                    for rec_a in rec_soup.find_all('a'):
                        if 'next lesson' in rec_a.get_text(separator=' ', strip=True).lower():
                            rec_href = rec_a.get('href')
                            if rec_href:
                                next_url = resolve_absolute_url(recovery_item["url"], rec_href)
                            break
                            
        return repaired_sequence
