"""将共享书名匹配规则接入文章检索，复用已解析的查询。"""

from functools import lru_cache

from sqlalchemy import func

from reader_lexicon.titles import TitleQuery


def title_rank(db, query, title, author):
    # Register on the connection in use, including SQLite databases restored from old deliveries.
    conn = db.connection().connection.driver_connection
    conn.create_function("reader_title_rank", 3, _rank, deterministic=True)
    return func.reader_title_rank(query, title, author)


@lru_cache(maxsize=128)
def _query(text):
    return TitleQuery(text)


def _rank(text, title, author):
    return _query(text).rank(title, author)
