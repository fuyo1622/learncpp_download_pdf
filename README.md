# LearnCpp PDF Offline Builder

This project is an automated pipeline that crawls the LearnCpp tutorial website, attempts to remove common navigation, comment, and ad-related wrappers from the HTML, and generates high-quality PDF files for offline reading. It supports generating either a single master PDF book or individual chapter PDFs.

The pipeline is fully resumable; if it crashes or is interrupted, it can pick up exactly where it left off using a state manifest. The final PDF output dynamically features explicit inline lesson titles clearly bounding sections to establish structured reading flows.

## Legal & Repository Note
**Please do not commit or publish the generated LearnCpp HTML/PDF artifacts.** 
The inputs (`workspaces/raw_html/`, `workspaces/cleaned_html/`), processing files (`workspaces/merged_html/`, `workspaces/manifest.json`), and generated content (`workspaces/output_pdfs/`) created by this pipeline are strict local machine artifacts mapped via your local `.gitignore`. Please honor this workflow when distributing configurations.

## Requirements

- Python 3.10+
- WeasyPrint and its system dependencies

## Installation

1. Clone or download the repository.
2. Install the required Python packages:

```bash
pip install -r requirements.txt
```

### Windows WeasyPrint / GTK+ Note
WeasyPrint requires GTK3 to render PDFs on Windows.
1. Download the latest GTK3 Windows installer from the official release channels (e.g., MSYS2).
2. For convenience, a Windows batch runner `run_learncpp.bat` is provided to seamlessly configure the system `Path` and execute the pipeline safely.

The `run_learncpp.bat` file dynamically loops your environment configurations evaluating Python installations and mapping GTK hooks robustly. 
You can manually override detections natively by setting these System Environment variables:
- `LEARNCPP_PYTHON`: Native path referencing your Python executable directly (e.g. `C:\Users\Name\anaconda3\python.exe`).
- `WEASYPRINT_DLL_DIRECTORIES`: Native path referencing your GTK bin folder directly (e.g. `C:\msys64\mingw64\bin`).

## Usage

### Using the Batch Runner (Windows)

**Standard Run**:
```cmd
run_learncpp.bat
```

**Clean / Fresh Run** (Safely wipes the previous `/workspaces` output folder):
```cmd
run_learncpp.bat --clean
```

**Smoke Test (First 10 pages only)**:
```cmd
run_learncpp.bat --smoke-test 10
```

**Resume Interrupted Crawl**:
```cmd
run_learncpp.bat --resume
```

### Direct Python Usage (Mac / Linux)

**Standard Run (Generate Master Book)**:
```bash
python main.py
```
Note: If `workspaces/` is already populated locally, running without `--resume` or `--clean` will fail gracefully to prevent accidental collisions.

**Clean / Fresh Run**:
```bash
python main.py --clean
```

**Quick Verification (Smoke Test)**:
```bash
python main.py --smoke-test 10
```

**Generate Per-Chapter PDFs**:
Instead of a single large file, generate individual PDFs for each chapter:
```bash
python main.py --per-chapter-pdf
```

## Output Directory Structure

By default, everything is stored inside the `workspaces/` directory:

- `workspaces/manifest.json`: The state file tracking completion progress natively utilizing contextual relative outputs.
- `workspaces/raw_html/`: Unprocessed HTML pages downloaded from the server.
- `workspaces/cleaned_html/`: HTML pages processed to remove site clutter.
- `workspaces/merged_html/`: Assembled HTML files used for WeasyPrint rendering.
- `workspaces/output_pdfs/chapters/`: Generated per-chapter PDF files.
- `workspaces/output_pdfs/book/`: Generated combined book PDF file.

## Limitations

- Generating the full combined book PDF can consume significant RAM depending on the WeasyPrint version and system resources.
- If LearnCpp significantly changes its HTML layout or CSS classes, the `parser/cleaner.py` and `crawler/discover.py` logic may need to be updated.
