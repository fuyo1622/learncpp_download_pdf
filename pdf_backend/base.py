from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from pathlib import Path

class BasePDFGenerator(ABC):
    """
    Abstract Base Class for PDF generation.
    Designed to allow drop-in replacements like Playwright or WeasyPrint.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize with optional configuration dict.
        config could include:
        - 'css_path': Path to print styling
        - 'title': Document Title
        - 'author': Document Author
        - 'margin': Margin configuration for pages
        """
        self.config = config or {}

    @abstractmethod
    def generate_pdf(self, html_path: Path, output_pdf_path: Path) -> Path:
        """
        Generate a PDF from a given HTML file.
        
        Args:
            html_path: Required path to the merged HTML document to render.
            output_pdf_path: Path where the resulting PDF should be saved.
            
        Returns:
            Path: The path to the successfully generated PDF.
            
        Raises:
            IOError: If reading the HTML or writing the PDF fails.
            RuntimeError: If the PDF generation backend encounters a rendering error.
        """
        pass
