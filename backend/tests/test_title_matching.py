import pytest
from reader_lexicon.titles import TitleQuery


@pytest.mark.parametrize("query", ["红与黑", "redandblack", "blackandred", "black red", "Le Rouge et le Noir"])
def test_known_translations_refer_to_real_editions(query):
    matcher = TitleQuery(query)
    assert matcher.rank("Le rouge et le noir: chronique du XIXe siècle") == 0
    assert matcher.rank("The Red and the Black: A Chronicle of 1830") == 0
    assert matcher.rank("An unrelated story", "Stendhal") is None
    assert matcher.rank("John Black, the Apostle of the Red River") is None


@pytest.mark.parametrize("query", ["coast river", "riverandcoast", "rivercoast", "coastandriver"])
def test_arbitrary_reordered_and_unspaced_titles(query):
    assert TitleQuery(query).rank("River and Coast: A Journey") is not None
    assert TitleQuery("jose").rank("River and Coast", "José Machado") is not None
