"""题目 CRUD 与草稿审核发布路由（/api/questions）。"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Question, Subject, User
from ..schemas import BatchQuestionAction, QuestionCreate, QuestionOut, QuestionPageOut, QuestionUpdate
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/questions", tags=["题目管理"])


@router.get("", response_model=QuestionPageOut)
def list_questions(
    subject_id: int | None = None,
    q_status: str | None = Query(default=None, alias="status"),
    q_type: str | None = Query(default=None, alias="type"),
    source_group: str | None = None,
    import_job_id: int | None = None,
    keyword: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """分页查询题目：管理员可按状态筛选草稿/已发布，学生只能看到已发布题目。"""
    stmt = select(Question)

    if current_user.role != "admin":
        stmt = stmt.where(Question.status == "published")
    elif q_status:
        stmt = stmt.where(Question.status == q_status)

    if subject_id is not None:
        stmt = stmt.where(Question.subject_id == subject_id)
    if q_type:
        stmt = stmt.where(Question.type == q_type)
    if source_group:
        stmt = stmt.where(Question.source_group == source_group)
    if import_job_id is not None:
        stmt = stmt.where(Question.import_job_id == import_job_id)
    if keyword and keyword.strip():
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(Question.stem.ilike(like) | Question.explanation.ilike(like))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = list(
        db.scalars(
            stmt.order_by(Question.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return QuestionPageOut(
        total=total,
        page=page,
        page_size=page_size,
        items=[QuestionOut.model_validate(q) for q in items],
    )


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(
    payload: QuestionCreate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.get(Subject, payload.subject_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="所属题库不存在")

    question = Question(**payload.model_dump())
    db.add(question)
    db.commit()
    db.refresh(question)
    return question


@router.put("/{question_id}", response_model=QuestionOut)
def update_question(
    question_id: int,
    payload: QuestionUpdate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题目不存在")

    updates = payload.model_dump(exclude_unset=True)
    if "subject_id" in updates and db.get(Subject, updates["subject_id"]) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标题库不存在")

    for k, v in updates.items():
        setattr(question, k, v)

    db.commit()
    db.refresh(question)
    return question


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(
    question_id: int,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题目不存在")
    db.delete(question)
    db.commit()


@router.post("/batch-publish")
def batch_publish_questions(
    payload: BatchQuestionAction,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """批量将草稿发布为正式题目（支持按勾选 ID、按导入任务、按科目一键发布）。"""
    stmt = update(Question).where(Question.status == "draft").values(status="published")
    if payload.ids:
        stmt = stmt.where(Question.id.in_(payload.ids))
    elif payload.import_job_id is not None:
        stmt = stmt.where(Question.import_job_id == payload.import_job_id)
    elif payload.subject_id is not None:
        stmt = stmt.where(Question.subject_id == payload.subject_id)
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请指定要发布的题目、导入任务或科目")

    res = db.execute(stmt)
    db.commit()
    return {"published": res.rowcount}


@router.post("/batch-delete")
def batch_delete_questions(
    payload: BatchQuestionAction,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not payload.ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请先勾选要删除的题目")
    res = db.execute(delete(Question).where(Question.id.in_(payload.ids)))
    db.commit()
    return {"deleted": res.rowcount}
