"""A small standard-library HTML reader for the structure tests."""

from html.parser import HTMLParser

HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


class Page(HTMLParser):
    """Collects tags, headings, tables, ids, links and the style text of one HTML document."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.tags, self.headings, self.tables, self.ids, self.links, self.styles = [], [], [], [], [], []
        self.title = ""
        self.html_attrs = {}
        self._heading = None
        self._table = None
        self._cell = None
        self._in = set()
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        self._in.add(tag)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "html":
            self.html_attrs = attrs
        if tag in HEADINGS:
            self._heading = [int(tag[1]), "", attrs.get("id")]
        if tag == "table":
            self._table = {"caption": "", "head": [], "rows": [], "has_thead": False}
        if self._table is not None:
            if tag == "thead":
                self._table["has_thead"] = True
            if tag == "tr":
                self._table["rows"].append([])
            if tag in ("th", "td"):
                self._cell = {"tag": tag, "scope": attrs.get("scope"), "text": "", "in_thead": "thead" in self._in}
                self._table["rows"][-1].append(self._cell)
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])

    def handle_endtag(self, tag):
        self._in.discard(tag)
        if tag in HEADINGS and self._heading:
            self.headings.append(tuple(self._heading))
            self._heading = None
        if tag in ("th", "td"):
            self._cell = None
        if tag == "table" and self._table is not None:
            self.tables.append(self._table)
            self._table = None

    def handle_data(self, data):
        if "title" in self._in:
            self.title += data
        if "style" in self._in:
            self.styles.append(data)
        if self._heading is not None:
            self._heading[1] += data
        if self._table is not None and "caption" in self._in:
            self._table["caption"] += data
        if self._cell is not None:
            self._cell["text"] += data

    def tag_names(self):
        return [name for name, _ in self.tags]
