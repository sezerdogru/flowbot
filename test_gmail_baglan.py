"""Gmail Test sekmesi: repo / yaml / token alanları ve 'Projeye Bağlan' butonu."""
import os
from html.parser import HTMLParser

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))
INDEX_PATH = os.path.join(ROOT, "index.html")


class PageParser(HTMLParser):
    """index.html'i gezer; input'ları ve button'ları (bulundukları etiket yığınıyla) toplar."""

    def __init__(self):
        super().__init__()
        self.inputs = []   # (attrs, ancestors)
        self.buttons = []  # {attrs, text, stack}
        self.stack = []
        self._button = None

    @staticmethod
    def _attrs(attrs):
        return {k: (v if v is not None else "") for k, v in attrs}

    def handle_starttag(self, tag, attrs):
        a = self._attrs(attrs)
        if tag == "input":
            self.inputs.append((a, list(self.stack)))
        elif tag == "button":
            self._button = {"attrs": a, "text": "", "stack": list(self.stack)}
        self.stack.append((tag, a))

    def handle_startendtag(self, tag, attrs):
        if tag == "input":
            self.inputs.append((self._attrs(attrs), list(self.stack)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag == "button" and self._button is not None:
            self.buttons.append(self._button)
            self._button = None

    def handle_data(self, data):
        if self._button is not None:
            self._button["text"] += data


def _page():
    with open(INDEX_PATH, encoding="utf-8") as f:
        html = f.read()
    p = PageParser()
    p.feed(html)
    p.close()
    return html, p


def _fields(p, name):
    return [item for item in p.inputs if item[0].get("name") == name]


def _gmail_sekmesinde(ancestors):
    return any(tag == "section" and "gmail" in (a.get("id") or "").lower()
               for tag, a in ancestors)


def test_index_html_exists():
    assert os.path.isfile(INDEX_PATH), f"{INDEX_PATH} dosyası yok"


def test_repo_yaml_token_fields_exist():
    _, p = _page()
    for name in ("repo", "yaml", "token"):
        assert _fields(p, name), f"name={name} alanı (input) eklenmedi"


def test_token_field_is_password_type():
    _, p = _page()
    fields = _fields(p, "token")
    assert fields, "token alanı yok"
    assert fields[0][0].get("type") == "password", "token alanı şifre tipinde değil"


def test_connect_button_exists():
    _, p = _page()
    buttons = [b for b in p.buttons if b["text"].strip() == "Projeye Bağlan"]
    assert buttons, "'Projeye Bağlan' butonu eklenmedi"


def test_fields_and_button_are_inside_gmail_test_tab():
    _, p = _page()
    for name in ("repo", "yaml", "token"):
        fields = _fields(p, name)
        assert fields, f"{name} alanı yok"
        assert _gmail_sekmesinde(fields[0][1]), f"{name} Gmail Test sekmesi dışında"
    buttons = [b for b in p.buttons if b["text"].strip() == "Projeye Bağlan"]
    assert buttons, "'Projeye Bağlan' butonu yok"
    assert _gmail_sekmesinde(buttons[0]["stack"]), "buton Gmail Test sekmesi dışında"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
