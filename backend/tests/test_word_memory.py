from uuid import uuid4

from app.api.routes import ensure_user
from app.api.wordbook import Passage, save_passage, remove, sources
from app.models.entities import Vocabulary
from app.services.word_memory import shadow_level


def passage(book="A", **changes):
    data = dict(kind="book", id=book, version_id="v1", title=book, block_no=0,
                text="A river.", start=2, end=7, term="river", event_id=uuid4())
    return Passage(**(data | changes))


def test_distinct_lookups_share_card_but_replays_do_not_count_or_revive(db):
    ensure_user(db)
    a = passage()
    card = save_passage(a, db)
    assert save_passage(a, db)["lookup_count"] == 1
    b = passage("B", definition="河流", definition_language="zh")
    assert save_passage(b, db)["lookup_count"] == 2
    assert len(sources(card["id"], db)) == 2
    assert db.get(Vocabulary, card["id"]).base_definition == "河流"
    remove(card["id"], db)
    assert save_passage(b, db)["inactive"]
    assert save_passage(passage(), db)["lookup_count"] == 1


def test_shadow_steps():
    assert [shadow_level(n, 0) for n in (1, 2, 3, 5, 10)] == [0, 0, 1, 2, 3]
    assert [shadow_level(10, n) for n in (4, 5, 14, 15)] == [3, 2, 2, 0]
