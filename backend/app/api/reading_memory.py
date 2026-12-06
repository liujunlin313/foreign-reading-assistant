"""Personal reading cues and idempotent receipts for visible occurrences."""
from typing import Literal
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.identity import current_user_id
from app.models.entities import PassageSurface, Vocabulary, VocabularyPassage, WordEncounter
from app.services.word_memory import location_key, shadow_level

router = APIRouter(prefix="/word-memory", tags=["vocabulary"])


@router.get("/active")
def active(db: Session = Depends(get_db)):
    visible = (Vocabulary.user_id == current_user_id(), Vocabulary.status != "mastered",
               Vocabulary.lookup_count >= 3, Vocabulary.unqueried_count < 15)
    rows = db.scalars(select(Vocabulary).where(*visible)).all()
    forms = {w.id: {w.term, w.lemma} for w in rows}
    if rows:
        for card, surface in db.execute(select(VocabularyPassage.vocabulary_id, PassageSurface.surface)
                .join(PassageSurface, PassageSurface.passage_id == VocabularyPassage.id)
                .join(Vocabulary, Vocabulary.id == VocabularyPassage.vocabulary_id)
                .where(*visible).distinct()):
            if card in forms and surface:
                forms[card].add(surface)
    return [{"id": w.id, "generation": w.lookup_count, "language": w.language,
             "forms": sorted(forms[w.id]), "acronym": ":abbr:" in w.normalized_term,
             "level": shadow_level(w.lookup_count, w.unqueried_count)} for w in rows]


class Encounter(BaseModel):
    word_id: str = Field(max_length=36)
    generation: int = Field(ge=3)
    kind: Literal["article", "book"]
    id: str = Field(min_length=1, max_length=128)
    version_id: str = Field(min_length=1, max_length=128)
    section: int = Field(ge=0)
    block_no: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class Batch(BaseModel):
    occurrences: list[Encounter] = Field(max_length=128)


@router.post("/encounters")
def encounters(batch: Batch, db: Session = Depends(get_db)):
    actor = current_user_id()
    changed = False
    for hit in batch.occurrences:
        if hit.end <= hit.start:
            continue
        eligible = (Vocabulary.id == hit.word_id, Vocabulary.user_id == actor,
                    Vocabulary.status != "mastered", Vocabulary.lookup_count == hit.generation,
                    Vocabulary.unqueried_count < 15)
        # Serialize against lookups from other devices before accepting an old generation.
        if not db.execute(update(Vocabulary).where(*eligible)
                          .values(unqueried_count=Vocabulary.unqueried_count)).rowcount:
            continue
        key = location_key(hit.kind, hit.id, hit.version_id, hit.section, hit.block_no, hit.start, hit.end)
        if db.execute(insert(WordEncounter).values(vocabulary_id=hit.word_id,
                      location_key=key).on_conflict_do_nothing()).rowcount:
            count = db.scalar(update(Vocabulary).where(*eligible)
                .values(unqueried_count=Vocabulary.unqueried_count+1).returning(Vocabulary.unqueried_count))
            changed |= count in (5, 15)
    db.commit()
    return {"changed": changed}
