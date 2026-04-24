import argparse
import sys
import logging
from process.pipeline import Pipeline

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    )
    
    parser = argparse.ArgumentParser(
        description="LearnCpp Offline PDF Crawler",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    parser.add_argument("--start-url", default="https://www.learncpp.com/", help="URL to start crawling from.")
    parser.add_argument("--output-dir", default="workspaces", help="Directory for generated files.")
    parser.add_argument("--delay", type=float, default=1.0, help="Delay in seconds between requests.")
    parser.add_argument("--max-pages", type=int, default=0, help="Maximum number of pages to download (0 = unlimited).")
    parser.add_argument("--smoke-test", type=int, default=0, help="Limit pipeline to the first N pages for testing.")
    parser.add_argument("--resume", action="store_true", help="Resume from an existing manifest if present.")
    parser.add_argument("--clean", action="store_true", help="Wipe the existing output directory and start fresh.")
    parser.add_argument("--per-chapter-pdf", action="store_true", help="Generate one PDF per chapter instead of a single book.")
    parser.add_argument("--pdf-name", default="LearnCpp_Master.pdf", help="Output filename for the combined book PDF.")
    parser.add_argument("--html-only", "--no-pdf", action="store_true", help="Write merged HTML files and skip PDF rendering.")
    
    args = parser.parse_args()
    
    if args.delay < 0:
        print("Error: --delay must be >= 0.", file=sys.stderr)
        sys.exit(1)
        
    if args.smoke_test < 0:
        print("Error: --smoke-test must be >= 0.", file=sys.stderr)
        sys.exit(1)
        
    if args.max_pages < 0:
        print("Error: --max-pages must be >= 0.", file=sys.stderr)
        sys.exit(1)
        
    try:
        pipeline = Pipeline(args)
        pipeline.run()
    except Exception as e:
        print(f"Pipeline crashed during execution: {e.__class__.__name__} - {str(e)}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
