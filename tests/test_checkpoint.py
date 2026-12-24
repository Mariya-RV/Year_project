from medbot.evaluation import edit_distance, table_counts


def test_cer_operations():
    assert edit_distance("кот", "кит") == 1
    assert edit_distance("", "45") == edit_distance("45", "") == 2
    assert edit_distance("abc", "abc") == 0


def test_swapped_values_preserve_cells_but_break_pairs():
    gold = [dict(name="A", value="1"), dict(name="B", value="2")]
    pred = [dict(name="A", value="2"), dict(name="B", value="1")]
    result = table_counts(gold, pred)
    assert result["names"] == result["values"] == 2
    assert result["tp"] == 0 and result["edits"] == 2
    assert result["chars"] == len("A\t1\nB\t2")


def test_extra_row_and_missing_rows():
    gold = [dict(name="A", value="1")]
    assert table_counts(gold, gold * 2)["fp"] == 1
    assert table_counts(gold, gold * 2)["values"] == 1
    assert table_counts(gold, [])["edits"] == 3


def test_tesseract_second_pass(monkeypatch):
    from medbot import tesseract

    primary = [dict(name="A", value="1")]
    more = primary + [dict(name="B", value="2")]
    calls = []

    def recognize(data, languages, mode):
        calls.append((languages, mode))
        return primary if mode == "6" else more

    monkeypatch.setattr(tesseract, "_pass", recognize)
    assert tesseract.extract(b"page") == more
    assert calls == [("eng+rus", "6"), ("rus+eng", "4")]
    calls.clear()
    primary.append(dict(name="C", value="3"))
    assert tesseract.extract(b"page") == primary
    assert calls == [("eng+rus", "6")]
