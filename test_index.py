import os
import re
import pytest

def test_index_html_exists():
    """Verify that index.html is present."""
    path = os.path.join(os.path.dirname(__file__), "index.html")
    assert os.path.isfile(path), f"index.html not found at {path}"

def test_sidebar_contains_gmail_test():
    """Check that the sidebar navigation lists the item ‘Gmail Test’."""
    with open(os.path.join(os.path.dirname(__file__), "index.html"), encoding="utf-8") as f:
        content = f.read()
    pattern = r"<nav.*?<ul>\s*<li><a[^>]*>Gmail Test</a>.*?</ul>"
    assert re.search(pattern, content, re.DOTALL), "Sidebar missing ‘Gmail Test’ link"

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
