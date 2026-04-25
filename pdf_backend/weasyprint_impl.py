import logging
import subprocess
import sys
from pathlib import Path
from typing import Optional, Dict, Any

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
        logging.getLogger("weasyprint").setLevel(logging.ERROR)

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

        css_path_arg = ""
        if self.config and 'css_path' in self.config:
            css_path = Path(self.config['css_path'])
            if css_path.exists():
                css_path_arg = str(css_path)
            else:
                logging.getLogger(__name__).warning(f"Provided CSS file not found: {css_path.absolute()}")

        render_script = Path(__file__).with_name("render_pdf.py")
        command = [
            sys.executable,
            str(render_script),
            str(html_path),
            str(output_pdf_path),
            str(html_path.parent),
        ]
        if css_path_arg:
            command.append(css_path_arg)

        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0:
            return output_pdf_path

        log_path = output_pdf_path.with_suffix(".weasyprint.log")
        log_path.write_text(
            "STDOUT:\n" + (result.stdout or "") + "\n\nSTDERR:\n" + (result.stderr or ""),
            encoding="utf-8",
        )
        killed_codes = {137, -9}
        fallback_hint = (
            "If this occurred during full Master PDF generation, it may be due to memory pressure; "
            "try --per-chapter-pdf or --smoke-test. Generated HTML or chapter outputs may still be usable."
        )
        if result.returncode in killed_codes:
            raise RuntimeError(
                "WeasyPrint was killed, possibly due to memory pressure. "
                f"Generated HTML was kept at {html_path}. Try --per-chapter-pdf or --smoke-test. "
                f"Full renderer log: {log_path}. {fallback_hint}"
            )
        stderr_summary = (result.stderr or result.stdout or "").strip().splitlines()[-5:]
        raise RuntimeError(
            "WeasyPrint subprocess failed with exit code "
            f"{result.returncode}. Full renderer log: {log_path}. "
            f"Summary: {' | '.join(stderr_summary)}. {fallback_hint}"
        )
