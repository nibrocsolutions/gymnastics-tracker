from app.ocr import parse_scores


def test_parse_labeled_scores():
    text = """
    Ella Corbin  Carolina Gymnastics Academy
    Vault 9.025  7
    Bars 9.225  4
    Beam 8.600  10
    Floor 9.300  4
    All-Around 36.150  7
    """
    found = parse_scores(text, "Ella Corbin")
    assert found["vault"] == 9.025
    assert found["bars"] == 9.225
    assert found["beam"] == 8.6
    assert found["floor"] == 9.3
    assert found["all_around"] == 36.15
    assert found["matched_name"] is True


def test_parse_score_row():
    text = "Corbin, Ella  CGA  9.025  9.225  8.600  9.300  36.150"
    found = parse_scores(text, "Ella Corbin")
    assert found["vault"] == 9.025
    assert found["floor"] == 9.3
    assert found["all_around"] == 36.15
