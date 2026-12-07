"""Static checks for the cart table. JavaScript is never executed."""
import re
from html.parser import HTMLParser
from pathlib import Path

from checks.common import expect, run

VOID = {"meta", "link", "br", "img", "input", "hr"}


class Page(HTMLParser):
    """Record the ancestry of every element id, th texts and script sources."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list = []
        self.ids: dict = {}
        self.headers: list = []
        self.scripts: list = []

    def handle_starttag(self, tag, attrs) -> None:
        attrs = dict(attrs)
        if tag == "script":
            self.scripts.append(attrs.get("src"))
        if tag in VOID:
            return
        self.stack.append((tag, attrs.get("id")))
        if attrs.get("id"):
            self.ids[attrs["id"]] = list(self.stack)
        if tag == "th":
            self.headers.append("")

    def handle_endtag(self, tag) -> None:
        while self.stack and self.stack.pop()[0] != tag:
            pass

    def handle_data(self, data) -> None:
        if self.stack and self.stack[-1][0] == "th":
            self.headers[-1] += data.strip()


def _page() -> Page:
    page = Page()
    page.feed(Path("web/index.html").read_text(encoding="utf-8"))
    return page


def _inside(page: Page, element_id: str, ancestor_id: str) -> bool:
    return any(i == ancestor_id for _, i in page.ids.get(element_id, [])[:-1])


def table() -> None:
    page = _page()
    expect("cart-table" in page.ids and page.ids["cart-table"][-1][0] == "table", "need a table with id cart-table")
    expect(_inside(page, "cart-table", "cart-root"), "cart-table must be inside cart-root")
    expect(page.headers == ["SKU", "Qty", "Unit price", "Line total"], f"header cells wrong: {page.headers}")
    expect("cart-body" in page.ids and page.ids["cart-body"][-1][0] == "tbody", "need a tbody with id cart-body")
    expect(_inside(page, "cart-body", "cart-table"), "cart-body must be inside cart-table")
    foot = page.ids.get("cart-total", [])
    expect(bool(foot) and foot[-1][0] == "td" and any(t == "tfoot" for t, _ in foot), "cart-total must be a td in a tfoot")
    expect(_inside(page, "cart-total", "cart-table"), "cart-total must be inside cart-table")


def functions() -> None:
    js = Path("web/app.js").read_text(encoding="utf-8")
    expect(re.search(r"function\s+formatCents\s*\(", js) is not None, "app.js must define function formatCents")
    expect(re.search(r"function\s+renderCart\s*\(", js) is not None, "app.js must define function renderCart")
    expect(len(re.findall(r"renderCart\s*\(", js)) >= 2, "renderCart must also be called")
    expect("cart-body" in js and "cart-total" in js, "app.js must use cart-body and cart-total")
    expect('"$"' in js or "'$'" in js or "`$" in js, "formatCents must output a dollar sign")
    expect("toFixed" not in js, "money must be formatted from integer cents, without toFixed")


def offline() -> None:
    page = _page()
    expect("app.js" in page.scripts, 'index.html must load app.js with a relative <script src="app.js">')
    for name in ("web/index.html", "web/app.js"):
        text = Path(name).read_text(encoding="utf-8")
        expect(re.search(r"https?://", text) is None, f"{name} must not contain http(s) URLs")


run({"table": table, "functions": functions, "offline": offline})
