"""Regression: the motion flag must exist before the elements upgrade.

``customElements.define`` upgrades the elements already present in the markup
synchronously, so a counter that reads ``html[data-cxj-animate]`` during its
upgrade sees ``null`` when the flag is assigned later in the script. The count up
then never runs and ``CXJ.snap()`` finds an empty ``counters`` array, so the
snap machinery the print profile relies on is dead code.

A real print test of the development report exposed exactly this: every KPI
stayed on its markup value from the first frame, because the flag was set on the
last line of the script.
"""

from codx.junior.media.providers.html_page import PAGE_JS, render_page_html

FLAG = 'root.setAttribute("data-cxj-animate","1")'


def test_motion_flag_is_set_before_the_first_element_definition():
    assert PAGE_JS.index(FLAG) < PAGE_JS.index("CXJ.define(")


def test_motion_flag_is_set_before_the_counter_reads_it():
    assert PAGE_JS.index(FLAG) < PAGE_JS.index('root.getAttribute("data-cxj-animate")')


def test_the_rendered_page_sets_the_flag_before_defining_the_elements():
    html = render_page_html(
        {"title": "T", "sections": [{"kind": "kpis", "items": [["a", 1]]}]}
    )
    text = html.decode("utf-8") if isinstance(html, bytes) else html
    assert text.index(FLAG) < text.index("CXJ.define(")


def test_the_motion_flag_is_never_set_twice():
    """One assignment: a second one would mean the ordering bug came back."""
    assert PAGE_JS.count(FLAG) == 1
