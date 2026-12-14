"""Orders written the way clients really send them. No Ollama or database needed."""

import pytest

from app.llm.order_list import parse_order_list

ROWS = """1- 40A DP MCB= 1NO
2- 10 A SP MCB=4NO
3-16 A SP MCB=6NO
4-6 modal plate=5NO
5- 6A switch=13NO"""


@pytest.mark.parametrize("heading", [
    "ALL LIVIA SERIES ", "ALL LIVIA SERIES\n", "Livia series: \n", "ALL LIVIA:\n", "livia\n",
])
def test_heading_applies_to_every_line(heading):
    parsed = parse_order_list(heading + ROWS)
    assert [item.series.lower() for item in parsed.items] == ["livia"] * 5
    assert [item.quantity for item in parsed.items] == [1, 4, 6, 5, 13]


@pytest.mark.parametrize("text", [
    "Hello sir\nlivia\n16A socket 6 nos\n6A switch - 13",
    "livia\n16A socket x 6\n6A switch: 13 pcs",
])
def test_bare_lines_without_numbering(text):
    assert [item.quantity for item in parse_order_list(text).items] == [6, 13]


def test_only_the_unclear_line_goes_to_the_model():
    asked = []

    def model(line, context):
        asked.append((line, context["series"]))
        return [], ["check this line"]

    parsed = parse_order_list("livia\n16A socket=6\nek fan regulator bhi bhej dena\n6A switch=13", model)
    assert asked == [("ek fan regulator bhi bhej dena", "livia")]
    assert len(parsed.items) == 2 and parsed.warnings == ["check this line"]
