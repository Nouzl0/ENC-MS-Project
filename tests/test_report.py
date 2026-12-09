import json
import re

from enc_ms_project import report


def test_page_inlines_template_and_data():
    html = report.page({"name": "a </script> b"})
    assert "__CSS__" not in html and "__JS__" not in html and "__DATA__" not in html
    assert ".viz-root" in html and "function compute(" in html
    # the data must not close its <script> element early, and must still parse back
    payload = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(payload) == {"name": "a </script> b"}
