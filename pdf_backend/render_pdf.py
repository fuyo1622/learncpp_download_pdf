import logging
import sys
from pathlib import Path

from weasyprint import CSS, HTML
from weasyprint.logger import LOGGER as WEASYPRINT_LOGGER


def main() -> int:
    if len(sys.argv) not in {4, 5}:
        print("usage: render_pdf.py input.html output.pdf base_dir [print.css]", file=sys.stderr)
        return 2

    input_html = Path(sys.argv[1])
    output_pdf = Path(sys.argv[2])
    base_dir = Path(sys.argv[3])
    css_path = Path(sys.argv[4]) if len(sys.argv) == 5 else None

    WEASYPRINT_LOGGER.setLevel(logging.WARNING)
    stylesheets = [CSS(filename=str(css_path))] if css_path and css_path.exists() else None
    HTML(filename=str(input_html), base_url=str(base_dir)).write_pdf(
        target=str(output_pdf),
        stylesheets=stylesheets,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
