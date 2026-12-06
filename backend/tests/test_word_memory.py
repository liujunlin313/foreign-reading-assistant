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
    explanation = "此处指一条河流。"
    save_passage(b.model_copy(update={"ai_definition":explanation}), db)
    assert {p["id"]:p["ai_definition"] for p in sources(card["id"],db)} == {"A":None, "B":explanation}
    assert db.get(Vocabulary, card["id"]).base_definition == "河流"
    remove(card["id"], db)
    assert save_passage(b, db)["inactive"]
    assert save_passage(passage(), db)["lookup_count"] == 1


def test_exposures_from_other_books_are_private_and_count_a_position_only_once(db):
    from app.api.reading_memory import active, encounters, Batch, Encounter
    from app.core.identity import active_user
    db.autoflush = False  # Production sessions batch writes.
    ensure_user(db)
    for _ in range(10):
        card = save_passage(passage(), db)
    assert active(db)[0]["level"] == 3
    def seen(n, book="B", generation=10):
        return Encounter(word_id=card["id"], generation=generation, kind="book", id=book,
                         version_id="v1", section=0, block_no=n, start=2, end=7)
    def submit(*rows):
        return encounters(Batch(occurrences=list(rows)), db)
    submit(seen(0,"A"))
    token = active_user.set("another-reader")
    try:
        assert active(db) == []
        submit(seen(0))
    finally:
        active_user.reset(token)
    for i in range(5):
        submit(seen(i),seen(i))
    assert active(db)[0]["level"] == 2
    submit(*(seen(i) for i in range(5,15)))
    assert active(db) == []
    save_passage(passage(), db)
    submit(seen(16),seen(0,generation=11))
    assert db.get(Vocabulary,card["id"]).unqueried_count == 0
    assert active(db)[0]["level"] == 3


def test_shadow_steps():
    assert [shadow_level(n, 0) for n in (1, 2, 3, 5, 10)] == [0, 0, 1, 2, 3]
    assert [shadow_level(10, n) for n in (4, 5, 14, 15)] == [3, 2, 2, 0]
