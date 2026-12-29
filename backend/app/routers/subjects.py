"""题库（科目）CRUD 路由（/api/subjects）。"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Question, Subject, User
from ..schemas import SubjectCreate, SubjectOut, SubjectUpdate
from ..security import require_admin

router = APIRouter(prefix="/api/subjects", tags=["题库管理"])


def _attach_counts(db: Session, subjects: list[Subject]) -> list[SubjectOut]:
    """一次聚合查询补齐每个科目的已发布/草稿题数，避免 N+1 查询问题。"""
    if not subjects:
        return []
    subject_ids = [s.id for s in subjects]
    rows = db.execute(
        select(
            Question.subject_id,
            func.sum(case((Question.status == "published", 1), else_=0)).label("pub"),
            func.sum(case((Question.status == "draft", 1), else_=0)).label("draft"),
        )
        .where(Question.subject_id.in_(subject_ids))
        .group_by(Question.subject_id)
    ).all()
    count_map = {r.subject_id: (int(r.pub or 0), int(r.draft or 0)) for r in rows}

    result: list[SubjectOut] = []
    for s in subjects:
        pub, draft = count_map.get(s.id, (0, 0))
        item = SubjectOut.model_validate(s)
        item.published_count = pub
        item.draft_count = draft
        result.append(item)
    return result


@router.get("", response_model=list[SubjectOut])
def list_subjects(db: Session = Depends(get_db)):
    subjects = list(db.scalars(select(Subject).order_by(Subject.id.desc())).all())
    return _attach_counts(db, subjects)


@router.get("/{subject_id}", response_model=SubjectOut)
def get_subject(subject_id: int, db: Session = Depends(get_db)):
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库不存在")
    return _attach_counts(db, [subject])[0]


@router.post("", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()
    exists = db.scalar(select(Subject).where(Subject.name == name))
    if exists is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="同名题库已存在")

    subject = Subject(
        name=name,
        description=payload.description.strip(),
        chapters=payload.chapters,
        created_by=admin.id,
    )
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return _attach_counts(db, [subject])[0]


@router.put("/{subject_id}", response_model=SubjectOut)
def update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库不存在")

    if payload.name is not None:
        new_name = payload.name.strip()
        dup = db.scalar(select(Subject).where(Subject.name == new_name, Subject.id != subject_id))
        if dup is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="同名题库已存在")
        subject.name = new_name
    if payload.description is not None:
        subject.description = payload.description.strip()
    if payload.chapters is not None:
        subject.chapters = payload.chapters

    db.commit()
    db.refresh(subject)
    return _attach_counts(db, [subject])[0]


@router.delete("/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subject(
    subject_id: int,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库不存在")
    db.delete(subject)
    db.commit()
