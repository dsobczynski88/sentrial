"""Build the RBQM SQL practice guide (SYNTHETIC DATA ONLY).

Starts a throw-away PostgreSQL server (the ``pgserver`` wheel bundles the binaries and ``psql``), creates the
``rbqm`` database with ``sql/01_schema.sql``, ``sql/02_load.sql`` and ``sql/03_toy_tables.sql``, executes every
example and exam answer in ``guide_content.py`` and captures the real results. It then writes:

* ``sql/04_examples.sql``, ``sql/05_practice_exam.sql`` and ``sql/06_exam_answers.sql`` (same text as the PDF);
* ``rbqm_sql_practice_guide.pdf`` (HTML printed to PDF with headless Microsoft Edge or Google Chrome).

Run from this folder:
    uv run --with pgserver --with "psycopg[binary]" --with pygments python build_guide.py
"""

from __future__ import annotations

import argparse
import datetime as dt
import decimal
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pgserver
import psycopg
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name

import guide_content as gc

HERE = Path(__file__).resolve().parent
DATASET = HERE.parent.parent
SQL_DIR = HERE / "sql"
PDF = HERE / "rbqm_sql_practice_guide.pdf"
SETUP_FILES = ["01_schema.sql", "02_load.sql", "03_toy_tables.sql"]
BROWSERS = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
]


# -- database ------------------------------------------------------------------------------------------
def start_database(pgdata: Path) -> tuple[object, str]:
    server = pgserver.get_server(pgdata, cleanup_mode="stop")
    psql = str(Path(pgserver.__file__).parent / "pginstall" / "bin" / "psql.exe")
    if not Path(psql).exists():
        psql = str(Path(pgserver.__file__).parent / "pginstall" / "bin" / "psql")
    uri = server.get_uri()
    subprocess.run([psql, "-q", "-c", "DROP DATABASE IF EXISTS rbqm;", "-c", "CREATE DATABASE rbqm;", "-d", uri],
                   check=True, capture_output=True)
    db = uri.rsplit("/", 1)[0] + "/rbqm"
    for name in SETUP_FILES:
        run = subprocess.run([psql, "-v", "ON_ERROR_STOP=1", "-q", "-f", str(SQL_DIR / name), "-d", db],
                             cwd=DATASET, capture_output=True, text=True)
        if run.returncode:
            raise SystemExit(f"{name} failed:\n{run.stderr}")
    subprocess.run([psql, "-q", "-c", "ALTER DATABASE rbqm SET search_path = rbqm, toy, public;", "-d", db],
                   check=True, capture_output=True)
    return server, db


def split_statements(sql: str) -> list[str]:
    return [s.strip() for s in re.split(r";\s*(?:\n|$)", sql) if s.strip()]


def fmt(value: object) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if value != 0 and abs(value) < 1e-3:
            return f"{value:.2e}"
        return f"{value:.4g}"
    if isinstance(value, decimal.Decimal):
        return format(value, "f")
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    if isinstance(value, dt.timedelta):
        return str(value)
    return str(value)


def execute(conn: psycopg.Connection, sql: str) -> dict:
    """Run every statement of ``sql`` in one transaction, keep the last result set, then roll back."""
    result: dict = {"columns": [], "rows": [], "rowcount": None}
    try:
        with conn.cursor() as cur:
            for statement in split_statements(sql):
                cur.execute(statement)
                if cur.description:
                    result = {"columns": [c.name for c in cur.description], "rows": cur.fetchall(),
                              "rowcount": cur.rowcount}
                else:
                    result = {"columns": [], "rows": [], "rowcount": cur.rowcount, "status": cur.statusmessage}
    finally:
        conn.rollback()
        conn.execute("DEALLOCATE ALL")
        conn.commit()
    return result


# -- HTML ----------------------------------------------------------------------------------------------
FORMATTER = HtmlFormatter(nowrap=True, style="friendly")
LEXERS = {name: get_lexer_by_name(name) for name in ("postgresql", "text", "powershell", "bash", "python")}


def inline(text: str) -> str:
    """Tiny inline markup: `code`, **bold**, [text](url)."""
    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', out)
    return out


def code_html(text: str, lang: str = "postgresql", caption: str | None = None) -> str:
    body = highlight(text.strip("\n"), LEXERS[lang], FORMATTER)
    cap = f'<div class="code-cap">{inline(caption)}</div>' if caption else ""
    return f'<div class="code-wrap">{cap}<pre class="code highlight">{body}</pre></div>'


def result_html(res: dict, max_rows: int) -> str:
    if not res["columns"]:
        status = res.get("status") or ""
        return f'<div class="result-meta">{html.escape(status)}</div>'
    if res["columns"] == ["QUERY PLAN"]:
        plan = "\n".join(r[0] for r in res["rows"])
        return f'<div class="result-cap">Plan</div><pre class="plan">{html.escape(plan)}</pre>'
    rows = res["rows"]
    shown = rows[:max_rows]
    head = "".join(f"<th>{html.escape(c)}</th>" for c in res["columns"])
    body = []
    for row in shown:
        cells = []
        for v in row:
            text = fmt(v)
            cls = ' class="null"' if v is None else (' class="num"' if isinstance(v, (int, float, decimal.Decimal))
                                                      and not isinstance(v, bool) else "")
            cells.append(f"<td{cls}>{html.escape(text)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    n = len(rows)
    more = f" &middot; first {len(shown)} shown" if n > len(shown) else ""
    meta = f'<div class="result-meta">{n} row{"s" if n != 1 else ""}{more}</div>'
    table = f'<table class="result"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>' \
        if shown else ""
    return f'<div class="result-cap">Result</div>{table}{meta}'


CSS = """
@page { size: Letter; margin: 0.65in 0.7in 0.75in 0.7in;
  @bottom-left { content: "SYNTHETIC DATA \\2014  ACME Company training material"; font: 7.5pt 'Segoe UI', Arial, sans-serif; color: #777; }
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 7.5pt 'Segoe UI', Arial, sans-serif; color: #777; }
}
@page :first { @bottom-left { content: none; } @bottom-right { content: none; } }
* { box-sizing: border-box; }
body { font: 10pt/1.45 'Segoe UI', Calibri, Arial, sans-serif; color: #1d2733; margin: 0; }
h1, h2, h3 { font-family: 'Segoe UI Semibold', 'Segoe UI', Arial, sans-serif; color: #12355b; break-after: avoid; }
h1 { font-size: 19pt; border-bottom: 3px solid #12355b; padding-bottom: 4px; margin: 0 0 12px; break-before: page; }
h2 { font-size: 13.5pt; margin: 20px 0 6px; border-bottom: 1px solid #c9d6e3; padding-bottom: 2px; }
h3 { font-size: 11pt; margin: 14px 0 4px; color: #1f4e79; }
h1 .num, h2 .num, h3 .num { color: #6b8fb5; margin-right: 6px; }
p { margin: 5px 0 7px; }
ul, ol { margin: 4px 0 8px 0; padding-left: 20px; }
li { margin: 2px 0; }
code { font: 8.8pt Consolas, 'Cascadia Mono', monospace; background: #eef2f7; padding: 0 3px; border-radius: 3px; }
a { color: #1f5fa8; text-decoration: none; }
.code-wrap { margin: 6px 0 4px; break-inside: avoid; }
.code-wrap.long, .code-wrap.long pre { break-inside: auto; }
.code-cap { font-size: 8.5pt; color: #555; margin-bottom: 2px; font-weight: 600; }
pre.code { font: 8.4pt/1.38 Consolas, 'Cascadia Mono', monospace; background: #f6f8fb; border: 1px solid #d9e1ea;
  border-left: 4px solid #4f81bd; padding: 7px 9px; margin: 0; white-space: pre-wrap; word-break: break-word; }
pre.plan { font: 7.8pt/1.3 Consolas, monospace; background: #fbfaf4; border: 1px solid #e4dfc4; padding: 6px 8px;
  margin: 2px 0 8px; white-space: pre-wrap; break-inside: avoid; }
.example { margin: 10px 0 14px; }
.example-title { font-weight: 600; color: #1f4e79; margin: 8px 0 2px; font-size: 10pt; break-after: avoid; }
.example-title .tag { display: inline-block; font-size: 7.5pt; color: #fff; background: #4f81bd; border-radius: 3px;
  padding: 0 5px; margin-right: 6px; vertical-align: 1px; }
.example-title .tag.toy { background: #8a6db1; }
.result-cap { font-size: 8pt; color: #555; font-weight: 600; margin: 5px 0 1px; break-after: avoid; }
table.result { border-collapse: collapse; font: 8pt/1.25 Consolas, 'Cascadia Mono', monospace; margin: 0 0 2px;
  max-width: 100%; }
table.result th { background: #e3eaf3; color: #12355b; text-align: left; padding: 2px 6px; border: 1px solid #c9d6e3;
  font-weight: 600; }
table.result td { padding: 1.5px 6px; border: 1px solid #dde4ec; vertical-align: top; }
table.result td.num { text-align: right; }
table.result td.null { color: #a0a8b3; font-style: italic; }
table.result tr:nth-child(even) td { background: #fafbfd; }
.result-meta { font-size: 7.8pt; color: #777; margin-bottom: 4px; }
table.doc { border-collapse: collapse; width: 100%; font-size: 8.8pt; margin: 6px 0 10px; break-inside: auto; }
table.doc th { background: #12355b; color: #fff; text-align: left; padding: 4px 6px; font-weight: 600; }
table.doc td { padding: 3px 6px; border-bottom: 1px solid #dde4ec; vertical-align: top; }
table.doc tr { break-inside: avoid; }
.caption { font-size: 8.5pt; color: #555; margin: -4px 0 10px; }
.note { border-radius: 4px; padding: 6px 10px; margin: 8px 0; break-inside: avoid; font-size: 9.4pt; }
.note .label { font-weight: 700; margin-right: 4px; }
.note.tip { background: #eaf5ea; border-left: 4px solid #3c8d40; }
.note.warn { background: #fdf1e6; border-left: 4px solid #d9822b; }
.note.practice { background: #eef3fb; border-left: 4px solid #4f81bd; }
.note.info { background: #f3f3f3; border-left: 4px solid #888; }
.explain { font-size: 9.3pt; margin: 4px 0 8px; }
.cover { height: 9.4in; display: flex; flex-direction: column; justify-content: space-between; }
.cover .band { background: linear-gradient(135deg, #12355b, #2c6aa6); color: #fff; padding: 44px 40px 36px; border-radius: 6px; }
.cover .band .title { display: block; font: 600 29pt/1.15 'Segoe UI Semibold', 'Segoe UI', Arial; margin: 0 0 14px; }
.cover .band .sub { font-size: 13pt; opacity: .93; }
.cover .synthetic { border: 2px solid #d9822b; color: #9a4f0b; background: #fff7ef; padding: 12px 16px; border-radius: 6px;
  font-size: 10pt; }
.cover .meta { font-size: 10pt; color: #444; }
.cover .meta b { color: #12355b; }
.toc { columns: 1; font-size: 10pt; }
.toc a { color: #1d2733; }
.toc .l1 { font-weight: 600; margin-top: 6px; }
.toc .l2 { margin-left: 18px; font-size: 9.2pt; color: #333; }
.question { border: 1px solid #c9d6e3; border-radius: 5px; padding: 6px 10px 6px; margin: 8px 0; break-inside: avoid; }
.question .qhead { font-weight: 700; color: #12355b; }
.question .meta { font-size: 8.3pt; color: #666; margin-left: 6px; font-weight: 400; }
.question .shape { font-size: 8.4pt; color: #555; margin-top: 3px; }
.question .space { height: 26px; }
.answer { margin: 10px 0 16px; }
.answer .qhead { font-weight: 700; color: #12355b; border-top: 1px solid #c9d6e3; padding-top: 6px; break-after: avoid; }
.stars { color: #d9822b; letter-spacing: 1px; }
svg text { font-family: 'Segoe UI', Arial, sans-serif; }
.page-break { break-after: page; }
.keep { break-inside: avoid; }
"""


class Builder:
    def __init__(self, conn: psycopg.Connection | None):
        self.conn = conn
        self.html: list[str] = []
        self.toc: list[tuple[int, str, str]] = []
        self.counters = [0, 0, 0]
        self.example_no = 0
        self.examples_sql: list[str] = []
        self.errors: list[str] = []
        self.current_h1 = ""

    def run(self, sql: str, label: str) -> dict:
        try:
            return execute(self.conn, sql)
        except Exception as exc:  # noqa: BLE001 - collect all failures, report at the end
            self.errors.append(f"{label}: {type(exc).__name__}: {exc}")
            return {"columns": ["error"], "rows": [[str(exc)]], "rowcount": 0}

    def heading(self, level: int, title: str, numbered: bool = True) -> None:
        anchor = f"s{len(self.toc) + 1}"
        num = ""
        if numbered:
            self.counters[level - 1] += 1
            for i in range(level, 3):
                self.counters[i] = 0
            num = ".".join(str(c) for c in self.counters[:level])
        if level == 1:
            self.current_h1 = num
            self.example_no = 0
        label = f'<span class="num">{num}</span>' if num else ""
        self.html.append(f'<h{level} id="{anchor}">{label}{inline(title)}</h{level}>')
        if level <= 2:
            self.toc.append((level, f"{num}  {title}" if num else title, anchor))
        if level == 1:
            self.examples_sql.append(f"\n-- {'=' * 100}\n-- {num} {title}\n-- {'=' * 100}\n")

    def block(self, b: object) -> None:
        if isinstance(b, gc.H):
            self.heading(b.level, b.title, b.numbered)
        elif isinstance(b, gc.P):
            self.html.append(f"<p>{inline(b.text)}</p>")
        elif isinstance(b, gc.UL):
            tag = "ol" if b.ordered else "ul"
            self.html.append(f"<{tag}>" + "".join(f"<li>{inline(i)}</li>" for i in b.items) + f"</{tag}>")
        elif isinstance(b, gc.Code):
            self.html.append(code_html(b.text, b.lang, b.caption))
        elif isinstance(b, gc.Note):
            label = {"tip": "Tip", "warn": "Pitfall", "practice": "Best practice", "info": "Note"}[b.kind]
            self.html.append(f'<div class="note {b.kind}"><span class="label">{label}:</span>{inline(b.text)}</div>')
        elif isinstance(b, gc.Tbl):
            head = "".join(f"<th>{inline(h)}</th>" for h in b.headers)
            rows = "".join("<tr>" + "".join(f"<td>{inline(str(c))}</td>" for c in r) + "</tr>" for r in b.rows)
            self.html.append(f'<table class="doc"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>')
            if b.caption:
                self.html.append(f'<div class="caption">{inline(b.caption)}</div>')
        elif isinstance(b, gc.Raw):
            self.html.append(b.html)
        elif isinstance(b, gc.PageBreak):
            self.html.append('<div class="page-break"></div>')
        elif isinstance(b, gc.Ex):
            self.example(b)
        else:
            raise TypeError(b)

    def example(self, b: gc.Ex) -> None:
        self.example_no += 1
        ident = f"{self.current_h1}.{self.example_no}" if self.current_h1 else str(self.example_no)
        tag = '<span class="tag toy">Toy</span>' if b.toy else '<span class="tag">Dataset</span>'
        long_sql = len(b.sql.strip().splitlines()) > 45
        # A code block taller than a page cannot be kept whole; let it split so the title stays with it.
        keep = "" if long_sql else ' class="keep"'
        code = code_html(b.sql)
        if long_sql:
            code = code.replace('class="code-wrap"', 'class="code-wrap long"', 1)
        self.html.append(f'<div class="example"><div{keep}><div class="example-title">{tag}Example {ident}: '
                         f'{inline(b.title)}</div>')
        if b.intro:
            self.html.append(f'<div class="explain">{inline(b.intro)}</div>')
        self.html.append(code + "</div>")
        if b.run:
            res = self.run(b.sql, f"Example {ident} ({b.title})")
            self.html.append(result_html(res, b.max_rows))
            if b.expect_rows is not None and len(res["rows"]) != b.expect_rows:
                self.errors.append(f"Example {ident}: expected {b.expect_rows} rows, got {len(res['rows'])}")
        if b.after:
            self.html.append(f'<div class="explain">{inline(b.after)}</div>')
        self.html.append("</div>")
        self.examples_sql.append(f"-- Example {ident}: {b.title}\n{b.sql.strip()}\n")

    # -- exam -----------------------------------------------------------------------------------------
    def exam(self, questions: list[gc.Q]) -> tuple[str, str, list[str]]:
        """Return (questions html, answers html) and the exam/answer SQL texts."""
        q_html, a_html = [], []
        q_sql, a_sql = [], []
        section = None
        for i, q in enumerate(questions, start=1):
            if q.section != section:
                section = q.section
                q_html.append(f"<h3>{inline(section)}</h3>")
                a_html.append(f"<h3>{inline(section)}</h3>")
            stars = '<span class="stars">' + "&#9733;" * q.level + "&#9734;" * (3 - q.level) + "</span>"
            meta = f'<span class="meta">{stars} &middot; {q.points} pts &middot; {inline(q.topic)}</span>'
            shape = ""
            res = None
            if q.sql:
                res = self.run(q.sql, f"Q{i}")
                if q.expect_rows is not None and len(res["rows"]) != q.expect_rows:
                    self.errors.append(f"Q{i}: expected {q.expect_rows} rows, got {len(res['rows'])}")
                if res["columns"] and res["columns"] != ["QUERY PLAN"]:
                    cols = ", ".join(f"<code>{html.escape(c)}</code>" for c in res["columns"])
                    n = len(res["rows"])
                    shape = (f'<div class="shape">Expected result: {n} row{"s" if n != 1 else ""} '
                             f'&middot; columns {cols}</div>')
            tables = f'<div class="shape">Tables: {inline(q.tables)}</div>' if q.tables else ""
            q_html.append(f'<div class="question"><div class="qhead">Q{i}.{meta}</div><div>{inline(q.text)}</div>'
                          f'{tables}{shape}</div>')
            a_html.append(f'<div class="answer"><div class="keep"><div class="qhead">Q{i}. <span style="font-weight:400">'
                          f'{inline(q.text)}</span></div>')
            if q.sql:
                a_html.append(code_html(q.sql) + "</div>")
                a_html.append(result_html(res, q.max_rows))
            else:
                a_html.append("</div>")
            if q.answer:
                a_html.append(f'<div class="explain"><b>Why:</b> {inline(q.answer)}</div>')
            a_html.append("</div>")
            wrapped = "\n".join("--   " + line for line in _wrap(q.text))
            q_sql.append(f"-- Q{i} [{q.section} | {q.topic} | {q.points} pts]\n{wrapped}\n"
                         + (f"--   Tables: {q.tables}\n" if q.tables else "") + "\n-- your answer:\n\n\n")
            a_sql.append(f"-- Q{i} [{q.section} | {q.topic}]\n{wrapped}\n"
                         + (q.sql.strip() + "\n" if q.sql else "")
                         + ("\n".join("--   " + line for line in _wrap("Why: " + q.answer)) + "\n" if q.answer else ""))
        return "".join(q_html), "".join(a_html), ["\n".join(q_sql), "\n".join(a_sql)]


def _wrap(text: str, width: int = 100) -> list[str]:
    import textwrap
    return textwrap.wrap(re.sub(r"[`*]", "", text), width) or [""]


def build_html(builder: Builder) -> tuple[str, list[str]]:
    for b in gc.BEFORE_EXAM:
        builder.block(b)
    builder.heading(1, "Practice exam")
    for b in gc.EXAM_INTRO:
        builder.block(b)
    questions_html, answers_html, exam_sql = builder.exam(gc.QUESTIONS)
    builder.html.append(questions_html)
    builder.heading(1, "Answer key")
    for b in gc.ANSWER_INTRO:
        builder.block(b)
    builder.html.append(answers_html)
    for b in gc.AFTER_EXAM:
        builder.block(b)

    toc = ['<h1 style="break-before:page" id="toc">Contents</h1><div class="toc">']
    for level, title, anchor in builder.toc:
        toc.append(f'<div class="l{level}"><a href="#{anchor}">{inline(title)}</a></div>')
    toc.append("</div>")
    style = CSS + FORMATTER.get_style_defs(".highlight")
    doc = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(gc.TITLE)}</title>"
           f"<style>{style}</style></head><body>{gc.cover_html()}{''.join(toc)}{''.join(builder.html)}</body></html>")
    return doc, exam_sql


def write_sql_files(builder: Builder, exam_sql: list[str]) -> None:
    header = ("-- {title}\n-- SYNTHETIC DATA ONLY. Generated by build_guide.py from guide_content.py; do not edit by hand.\n"
              "-- Prerequisite: 01_schema.sql, 02_load.sql and 03_toy_tables.sql have been run, and\n"
              "--               ALTER DATABASE rbqm SET search_path = rbqm, toy, public;\n")
    (SQL_DIR / "04_examples.sql").write_text(
        header.format(title="Worked examples") + "".join(builder.examples_sql), encoding="utf-8")
    (SQL_DIR / "05_practice_exam.sql").write_text(
        header.format(title="Practice exam (questions only)") + "\n" + exam_sql[0], encoding="utf-8")
    (SQL_DIR / "06_exam_answers.sql").write_text(
        header.format(title="Practice exam answer key") + "\n" + exam_sql[1], encoding="utf-8")


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    browser = next((b for b in BROWSERS if b.is_file()), None)
    if browser is None:
        raise SystemExit("No Edge or Chrome found to print the PDF; open the HTML and print it instead.")
    profile = Path(tempfile.mkdtemp(prefix="guide_browser_"))
    tmp_pdf = profile / "guide.pdf"
    try:
        subprocess.run([str(browser), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={profile}", f"--print-to-pdf={tmp_pdf}", html_path.as_uri()],
                       check=True, capture_output=True, timeout=300)
        if not tmp_pdf.is_file():
            raise SystemExit("The browser did not write a PDF.")
        shutil.copyfile(tmp_pdf, pdf_path)
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--html", type=Path, help="Also keep the intermediate HTML at this path.")
    args = parser.parse_args()
    pgdata = Path(tempfile.gettempdir()) / "rbqm_sql_guide_pg"
    server, db = start_database(pgdata)
    try:
        with psycopg.connect(db) as conn:
            builder = Builder(conn)
            doc, exam_sql = build_html(builder)
    finally:
        server.cleanup()
    if builder.errors:
        print("\n".join(builder.errors), file=sys.stderr)
        return 1
    write_sql_files(builder, exam_sql)
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "rbqm_sql_practice_guide.html"
        html_path.write_text(doc, encoding="utf-8")
        if args.html:
            shutil.copyfile(html_path, args.html)
        print_pdf(html_path, PDF)
    print(f"OK: {PDF.name} ({PDF.stat().st_size // 1024} KB), {len(gc.QUESTIONS)} questions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
