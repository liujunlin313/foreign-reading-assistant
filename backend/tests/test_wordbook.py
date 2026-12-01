import pytest
from fastapi import HTTPException
from app.api.routes import ensure_user
from app.api.wordbook import Passage, Mastery, lookup, mark, sources, remove, save_passage
from app.models.entities import Paragraph, Vocabulary
from app.services.article_import import import_article


def test_second_occurrence_and_version_are_retained(db):
    user = ensure_user(db)
    article, _ = import_article(db, user.id, {"title": "A river", "content": "A bank. Near the bank.", "source_type": "upload"})
    para = db.query(Paragraph).filter_by(version_id=article.current_version_id).one()
    p = Passage(kind="article", id=article.id, version_id=para.version_id, title=article.title,
                paragraph_id=para.id, block_no=0, start=17, end=21, text=para.content, term="bank")
    word_id = save_passage(p, db)["id"]
    save_passage(p, db)
    origin, = sources(word_id, db)
    assert (origin["start"], origin["end"], origin["context"]) == (17, 21, "Near the bank.")
    with pytest.raises(HTTPException) as error:
        save_passage(p.model_copy(update={"start":0}), db)
    assert error.value.status_code == 422
    assert mark(word_id, Mastery(mastery_level=5), db)["status"] == "mastered"
    remove(word_id, db)
    assert db.get(Vocabulary, word_id) is None


def test_book_passage_without_article_and_local_dictionary(db):
    p = Passage(kind="book", id="2600", version_id="abc", section=2, block_no=11, start=2, end=6,
                text="A bank beside the river.", term="bank", title="War and Peace",
                definition=lookup("bank")["definition"])
    item = save_passage(p, db)
    origin, = sources(item["id"], db)
    assert (origin["kind"], origin["section"], origin["block_no"]) == ("book", 2, 11)
    assert db.get(Vocabulary, item["id"]).base_definition == "银行；河岸"

