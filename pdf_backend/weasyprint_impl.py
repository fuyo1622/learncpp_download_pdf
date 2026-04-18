import logging
from pathlib import Path
from typing import Optional, Dict, Any

from weasyprint import HTML, CSS
from weasyprint.logger import LOGGER as WEASYPRINT_LOGGER

from .base import BasePDFGenerator

class WeasyPrintGenerator(BasePDFGenerator):
    """
    Concrete implementation of PDF generation using WeasyPrint.
    """
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self._configure_logger()

    def _configure_logger(self):
        """Suppress non-critical CSS/font warnings to prevent console flooding."""
        # WeasyPrint can be extremely verbose if it encounters unsupported CSS or missing fonts
        WEASYPRINT_LOGGER.setLevel(logging.ERROR)

    def generate_pdf(self, html_path: Path, output_pdf_path: Path) -> Path:
        """
        Renders the final PDF using WeasyPrint.
        Automatically injects the CSS file if specified in the configuration.
        """
        html_path = Path(html_path)
        output_pdf_path = Path(output_pdf_path)

        # Pre-flight check
        if not html_path.exists() or not html_path.is_file():
            raise IOError(f"Input HTML file does not exist: {html_path.absolute()}")

        # Ensure output directory exists before generating the PDF
        if output_pdf_path.parent:
            output_pdf_path.parent.mkdir(parents=True, exist_ok=True)

        css_files = []
        if self.config and 'css_path' in self.config:
            css_path = Path(self.config['css_path'])
            if css_path.exists():
                css_files.append(CSS(filename=str(css_path)))
            else:
                logging.getLogger(__name__).warning(f"Provided CSS file not found: {css_path.absolute()}")

        try:
            # Load the HTML
            html = HTML(filename=str(html_path))
            
            # Generate the PDF
            html.write_pdf(target=str(output_pdf_path), stylesheets=css_files if css_files else None)
            
            return output_pdf_path
        except Exception as e:
            # Wrap in generic RuntimeError so the caller doesn't need to import WeasyPrint specifically
            raise RuntimeError(f"WeasyPrint rendering failed: {str(e)}") from e
