import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from bs4 import BeautifulSoup

from pdf_backend.weasyprint_impl import WeasyPrintGenerator
from parser.cleaner import clean_html
from process.merger import Merger


class CleanerTests(unittest.TestCase):
    def test_preserves_solutions_and_numbers_simple_multiline_code(self):
        html = """
        <html><body><article>
          <h1 class="entry-title">1.x -- Chapter 1 summary and quiz</h1>
          <div class="entry-content">
            <details><summary>Show Solution</summary>
              <p id="solution">Answer text</p>
              <pre><code>int main()

return 0;</code></pre>
            </details>
          </div>
        </article></body></html>
        """
        soup = BeautifulSoup(clean_html(html, "https://www.learncpp.com/cpp-tutorial/quiz/"), "lxml")

        details = soup.find("details")
        self.assertIsNotNone(details)
        self.assertTrue(details.has_attr("open"))
        self.assertEqual(details["aria-expanded"], "true")
        self.assertIn("Answer text", soup.get_text(" "))

        lines = soup.select("pre.numbered-code .code-line")
        self.assertEqual([line["data-line-number"] for line in lines], ["1", "2", "3"])
        self.assertEqual(soup.select_one(".line-content").get_text(), "int main()")
        self.assertNotIn("line-no", str(soup))
        code_children = soup.select_one("pre.numbered-code code").contents
        self.assertFalse(any(child == "\n" for child in code_children))

    def test_skips_complex_code_with_multiline_span(self):
        html = """
        <html><body><article><div class="entry-content">
          <pre><code><span class="comment">/* one
two */</span>
int x;</code></pre>
        </div></article></body></html>
        """
        soup = BeautifulSoup(clean_html(html, "https://www.learncpp.com/cpp-tutorial/example/"), "lxml")
        self.assertIsNone(soup.select_one("pre.numbered-code"))
        self.assertIn("/* one\ntwo */", soup.find("code").get_text())

    def test_tabs_lazy_images_and_iframes_are_printable(self):
        html = """
        <html><head><link rel="stylesheet" media="print" href="/print.css"></head><body><article>
          <div class="entry-content">
            <button aria-controls="gcc">GCC</button>
            <div id="gcc" role="tabpanel" hidden aria-hidden="true" style="display: none">gcc text</div>
            <a href="#ordinary-section">See section</a>
            <h2 id="ordinary-section">Ordinary section</h2>
            <img data-src="/images/pic.png" loading="lazy">
            <iframe src="https://www.youtube.com/embed/abc123"></iframe>
          </div>
        </article></body></html>
        """
        soup = BeautifulSoup(clean_html(html, "https://www.learncpp.com/cpp-tutorial/example/"), "lxml")
        panel = soup.find(id="gcc")
        self.assertIsNotNone(panel)
        self.assertFalse(panel.has_attr("hidden"))
        self.assertFalse(panel.has_attr("aria-hidden"))
        self.assertIsNotNone(soup.find(class_="tab-panel-label"))
        previous = soup.find(id="ordinary-section").find_previous_sibling()
        previous_class = previous.get("class") if hasattr(previous, "get") else None
        self.assertNotEqual(previous_class, ["tab-panel-label"])
        self.assertEqual(soup.find("img")["src"], "https://www.learncpp.com/images/pic.png")
        self.assertIsNone(soup.find("iframe"))
        self.assertEqual(
            soup.find(class_="embedded-placeholder").find("a")["href"],
            "https://www.youtube.com/watch?v=abc123",
        )


class MergerTests(unittest.TestCase):
    def test_namespaces_duplicate_ids_and_rewrites_master_links(self):
        temp_root = Path.cwd() / ".test_tmp"
        temp_root.mkdir(exist_ok=True)
        root = temp_root / "merger_case"
        lessons = root / "lessons"
        lessons.mkdir(parents=True, exist_ok=True)
        first = lessons / "first.html"
        second = lessons / "second.html"
        first.write_text(
            """
            <html><body><div class="lesson-container">
              <h1>1.1 -- First lesson</h1>
              <p id="quiz">Quiz</p>
              <a href="#quiz">same lesson</a>
              <a href="https://www.learncpp.com/cpp-tutorial/second/#quiz">next quiz</a>
            </div></body></html>
            """,
            encoding="utf-8",
        )
        second.write_text(
            """
            <html><body><div class="lesson-container">
              <h1>1.2 -- Second lesson</h1>
              <p id="quiz">Quiz</p>
            </div></body></html>
            """,
            encoding="utf-8",
        )

        merger = Merger(root)
        chapter = merger.merge_chapter(
            "chapter_1",
            "C++ Basics",
            [
                (first, "1.1 -- First lesson", "https://www.learncpp.com/cpp-tutorial/first/"),
                (second, "1.2 -- Second lesson", "https://www.learncpp.com/cpp-tutorial/second/"),
            ],
            "chapter_1.html",
        )
        master = merger.merge_book([chapter])
        soup = BeautifulSoup(master.read_text(encoding="utf-8"), "lxml")

        ids = [tag["id"] for tag in soup.find_all(id=True)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("lesson-1-1", ids)
        self.assertIn("lesson-1-1__quiz", ids)
        self.assertIn("lesson-1-2__quiz", ids)
        self.assertIsNotNone(soup.find("nav", id="table-of-contents"))
        self.assertIsNotNone(soup.find("a", href="#lesson-1-1__quiz"))
        self.assertIsNotNone(soup.find("a", href="#lesson-1-2__quiz"))


class WeasyPrintErrorTests(unittest.TestCase):
    def _write_input_html(self):
        temp_root = Path.cwd() / ".test_tmp" / "weasyprint_case"
        temp_root.mkdir(parents=True, exist_ok=True)
        html_path = temp_root / "input.html"
        html_path.write_text("<html><body>PDF</body></html>", encoding="utf-8")
        return html_path, temp_root / "out.pdf"

    def test_generic_nonzero_error_includes_return_code_summary_and_hint(self):
        html_path, output_path = self._write_input_html()
        generator = WeasyPrintGenerator()
        result = CompletedProcess(args=[], returncode=1, stdout="out line", stderr="first\nlast")

        with patch("pdf_backend.weasyprint_impl.subprocess.run", return_value=result):
            with self.assertRaises(RuntimeError) as caught:
                generator.generate_pdf(html_path, output_path)

        message = str(caught.exception)
        self.assertIn("exit code 1", message)
        self.assertIn("last", message)
        self.assertIn("may be due to memory pressure", message)
        self.assertIn("--per-chapter-pdf", message)
        self.assertIn("--smoke-test", message)

    def test_killed_return_code_uses_suspected_oom_wording(self):
        html_path, output_path = self._write_input_html()
        generator = WeasyPrintGenerator()
        result = CompletedProcess(args=[], returncode=-9, stdout="", stderr="killed")

        with patch("pdf_backend.weasyprint_impl.subprocess.run", return_value=result):
            with self.assertRaises(RuntimeError) as caught:
                generator.generate_pdf(html_path, output_path)

        message = str(caught.exception)
        self.assertIn("was killed", message)
        self.assertIn("possibly due to memory pressure", message)
        self.assertIn("--per-chapter-pdf", message)


if __name__ == "__main__":
    unittest.main()
