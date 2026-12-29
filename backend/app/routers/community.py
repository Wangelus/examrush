"""社区共享 Markdown 资料库、众包审核（赞/踩/评论楼中楼）、SHA-256 防冗余与同考纲域双班比对路由（/api/community）。"""
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    ImportJob,
    MaterialComment,
    MaterialVote,
    Question,
    QuestionMention,
    StudyMaterial,
    Subject,
    User,
)
from ..schemas import (
    MaterialCommentCreate,
    MaterialCompareRequest,
    MaterialExtractRequest,
    MaterialTextCreate,
    MaterialVoteRequest,
)
from ..security import get_current_user, require_admin
from ..services.community import (
    compare_multiple_materials,
    compare_two_materials,
    compute_content_hash,
    find_similar_question,
    recompute_review_status,
)
from ..services.parsers import extract_docx_text, extract_pdf_text, parse_questions_from_text

router = APIRouter(prefix="/api/community", tags=["社区资料与众审"])

ALLOWED_EXTS = {".docx", ".md", ".txt", ".pdf"}
MAX_UPLOAD_BYTES = 15 * 1024 * 1024


def _resolve_or_create_subject(
    db: Session,
    user: User,
    subject_id: int | None,
    subject_name: str = "",
) -> Subject:
    """按已有 subject_id 查找，或根据用户输入的自定义科目名称自动复用/新建科目。"""
    if subject_id is not None:
        subj = db.get(Subject, subject_id)
        if subj is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标科目不存在")
        return subj

    clean_name = subject_name.strip()
    if not clean_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请选择已有科目或输入新科目名称")
    if len(clean_name) > 100:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="科目名称不能超过 100 个字符")

    existing = db.scalar(select(Subject).where(func.lower(Subject.name) == clean_name.lower()))
    if existing is not None:
        return existing

    new_subj = Subject(
        name=clean_name,
        description=f"由 {user.nickname or user.username} 分享社区资料时自动创建",
        created_by=user.id,
    )
    db.add(new_subj)
    db.flush()
    return new_subj


def _serialize_material(
    m: StudyMaterial,
    subject_name: str,
    uploader_name: str,
    comment_count: int,
    my_vote: int,
    include_content: bool = False,
) -> dict:
    data = {
        "id": m.id,
        "subject_id": m.subject_id,
        "subject_name": subject_name,
        "uploader_id": m.uploader_id,
        "uploader_name": uploader_name,
        "semester": m.semester,
        "education_level": m.education_level,
        "major": m.major,
        "teacher_name": m.teacher_name,
        "class_name": m.class_name,
        "stage": m.stage,
        "title": m.title,
        "source_format": m.source_format,
        "content_hash": m.content_hash[:12],
        "confirmations": m.confirmations or [],
        "confirmation_count": 1 + len(m.confirmations or []),
        "upvotes": m.upvotes,
        "downvotes": m.downvotes,
        "net_score": (m.upvotes or 0) - (m.downvotes or 0),
        "review_status": m.review_status,
        "extracted_job_id": m.extracted_job_id,
        "comment_count": comment_count,
        "my_vote": my_vote,
        "preview": (m.content_md or "")[:180],
        "created_at": m.created_at,
    }
    if include_content:
        data["content_md"] = m.content_md
    return data


def _save_or_dedup_material(
    db: Session,
    user: User,
    subject: Subject,
    title: str,
    semester: str,
    education_level: str,
    major: str,
    teacher_name: str,
    class_name: str,
    stage: str,
    source_format: str,
    content_md: str,
) -> dict:
    md = content_md.strip()
    if len(md) < 10:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="资料有效文本内容过短（至少 10 个字）")

    chash = compute_content_hash(md)
    existing = db.scalar(
        select(StudyMaterial).where(
            StudyMaterial.subject_id == subject.id,
            StudyMaterial.content_hash == chash,
        )
    )

    if existing is not None:
        # SHA-256 命中完全相同资料 → 防冗余！不新建副本，只追加印证记录
        confs = list(existing.confirmations or [])
        conf_entry = {
            "user_id": user.id,
            "user_name": user.nickname or user.username,
            "semester": semester.strip() or existing.semester,
            "education_level": education_level,
            "major": major.strip() or "通用",
            "teacher_name": teacher_name.strip(),
            "class_name": class_name.strip(),
            "stage": stage.strip() or existing.stage,
            "at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        already = any(
            c.get("user_id") == user.id and c.get("class_name") == conf_entry["class_name"] for c in confs
        )
        if not already and existing.uploader_id != user.id:
            confs.append(conf_entry)
            existing.confirmations = confs
            db.commit()
            db.refresh(existing)
        elif not already and conf_entry["class_name"] and conf_entry["class_name"] != existing.class_name:
            confs.append(conf_entry)
            existing.confirmations = confs
            db.commit()
            db.refresh(existing)

        uploader = db.get(User, existing.uploader_id) if existing.uploader_id else None
        cc = int(
            db.scalar(
                select(func.count()).select_from(MaterialComment).where(MaterialComment.material_id == existing.id)
            )
            or 0
        )
        vote = db.scalar(
            select(MaterialVote.value).where(MaterialVote.material_id == existing.id, MaterialVote.user_id == user.id)
        )
        return {
            "deduplicated": True,
            "message": "检测到完全相同的资料已存在（SHA-256 指纹一致），已自动合并为印证记录，避免存储冗余。",
            "material": _serialize_material(
                existing,
                subject.name,
                (uploader.nickname or uploader.username) if uploader else "匿名同学",
                cc,
                int(vote or 0),
                include_content=True,
            ),
        }

    mat = StudyMaterial(
        subject_id=subject.id,
        uploader_id=user.id,
        semester=semester.strip() or "2026-2027-1",
        education_level=education_level or "本科",
        major=major.strip() or "通用",
        teacher_name=teacher_name.strip(),
        class_name=class_name.strip(),
        stage=stage.strip() or "期末划重点",
        title=title.strip(),
        source_format=source_format,
        content_md=md,
        content_hash=chash,
        confirmations=[],
        upvotes=0,
        downvotes=0,
        review_status="reviewing",
    )
    db.add(mat)
    db.commit()
    db.refresh(mat)

    return {
        "deduplicated": False,
        "message": "资料已统一转为 Markdown 发布到社区，欢迎同学们点赞、评论共同审核！",
        "material": _serialize_material(
            mat,
            subject.name,
            user.nickname or user.username,
            0,
            0,
            include_content=True,
        ),
    }


@router.get("/materials")
def list_materials(
    subject_id: int | None = None,
    semester: str | None = None,
    education_level: str | None = None,
    major: str | None = None,
    teacher_name: str | None = None,
    stage: str | None = None,
    review_status: str | None = None,
    keyword: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查询社区资料列表 + 可用考纲筛选维度选项（学期/专业/老师）。"""
    stmt = (
        select(StudyMaterial, Subject.name, User.nickname, User.username)
        .join(Subject, Subject.id == StudyMaterial.subject_id)
        .outerjoin(User, User.id == StudyMaterial.uploader_id)
    )
    if subject_id is not None:
        stmt = stmt.where(StudyMaterial.subject_id == subject_id)
    if semester:
        stmt = stmt.where(StudyMaterial.semester == semester)
    if education_level:
        stmt = stmt.where(StudyMaterial.education_level == education_level)
    if major:
        stmt = stmt.where(StudyMaterial.major == major)
    if teacher_name:
        stmt = stmt.where(StudyMaterial.teacher_name == teacher_name)
    if stage:
        stmt = stmt.where(StudyMaterial.stage == stage)
    if review_status:
        stmt = stmt.where(StudyMaterial.review_status == review_status)
    if keyword and keyword.strip():
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(StudyMaterial.title.ilike(like) | StudyMaterial.content_md.ilike(like))

    rows = db.execute(
        stmt.order_by(
            (StudyMaterial.upvotes - StudyMaterial.downvotes).desc(),
            StudyMaterial.id.desc(),
        ).limit(100)
    ).all()

    mat_ids = [r[0].id for r in rows]
    comment_counts = (
        dict(
            db.execute(
                select(MaterialComment.material_id, func.count())
                .where(MaterialComment.material_id.in_(mat_ids))
                .group_by(MaterialComment.material_id)
            ).all()
        )
        if mat_ids
        else {}
    )
    my_votes = (
        dict(
            db.execute(
                select(MaterialVote.material_id, MaterialVote.value).where(
                    MaterialVote.material_id.in_(mat_ids),
                    MaterialVote.user_id == current_user.id,
                )
            ).all()
        )
        if mat_ids
        else {}
    )

    items = [
        _serialize_material(
            m,
            sname,
            unick or uname or "匿名同学",
            int(comment_counts.get(m.id, 0)),
            int(my_votes.get(m.id, 0)),
            include_content=False,
        )
        for m, sname, unick, uname in rows
    ]

    # 返回当前库中出现过的维度选项，方便前端下拉筛选
    all_meta = db.execute(
        select(StudyMaterial.semester, StudyMaterial.major, StudyMaterial.teacher_name).distinct()
    ).all()
    facets = {
        "semesters": sorted({r[0] for r in all_meta if r[0]}),
        "majors": sorted({r[1] for r in all_meta if r[1]}),
        "teachers": sorted({r[2] for r in all_meta if r[2]}),
    }
    return {"total": len(items), "facets": facets, "items": items}


@router.get("/materials/{material_id}")
def get_material_detail(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """获取单篇社区资料完整 Markdown 正文与楼中楼评论树。"""
    m = db.get(StudyMaterial, material_id)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="社区资料不存在")

    subj = db.get(Subject, m.subject_id)
    uploader = db.get(User, m.uploader_id) if m.uploader_id else None
    vote = db.scalar(
        select(MaterialVote.value).where(MaterialVote.material_id == m.id, MaterialVote.user_id == current_user.id)
    )

    comment_rows = db.execute(
        select(MaterialComment, User.nickname, User.username, User.role)
        .outerjoin(User, User.id == MaterialComment.user_id)
        .where(MaterialComment.material_id == m.id)
        .order_by(MaterialComment.id.asc())
    ).all()

    nodes: dict[int, dict] = {}
    roots: list[dict] = []
    for c, nick, uname, role in comment_rows:
        node = {
            "id": c.id,
            "material_id": c.material_id,
            "user_id": c.user_id,
            "author_name": nick or uname or "已注销用户",
            "author_role": role or "student",
            "parent_id": c.parent_id,
            "tag": c.tag,
            "content": c.content,
            "created_at": c.created_at,
            "replies": [],
        }
        nodes[c.id] = node

    for c, *_ in comment_rows:
        node = nodes[c.id]
        if c.parent_id and c.parent_id in nodes:
            nodes[c.parent_id]["replies"].append(node)
        else:
            roots.append(node)

    return {
        "material": _serialize_material(
            m,
            subj.name if subj else "",
            (uploader.nickname or uploader.username) if uploader else "匿名同学",
            len(comment_rows),
            int(vote or 0),
            include_content=True,
        ),
        "comments": roots,
    }


@router.post("/materials/upload", status_code=status.HTTP_201_CREATED)
async def upload_community_material(
    subject_id: int | None = Form(default=None),
    subject_name: str = Form(default=""),
    title: str = Form(default=""),
    semester: str = Form(default="2026-2027-1"),
    education_level: str = Form(default="本科"),
    major: str = Form(default="通用"),
    teacher_name: str = Form(default=""),
    class_name: str = Form(default=""),
    stage: str = Form(default="期末划重点"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """学生/管理员上传 .docx / .md / .txt / .pdf 资料 → 统一转为 Markdown 存库（支持自定义新建科目 + SHA-256 防冗余）。"""
    subject = _resolve_or_create_subject(db, current_user, subject_id, subject_name)

    if education_level not in ("本科", "专科", "专升本", "通用"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="培养层次不合法")

    filename = file.filename or "material.md"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"暂不支持 {ext}，支持：{', '.join(sorted(ALLOWED_EXTS))}",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传文件为空")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="单文件不能超过 15MB")

    try:
        if ext == ".docx":
            md_text = extract_docx_text(raw_bytes)
        elif ext in (".md", ".txt"):
            try:
                md_text = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError:
                md_text = raw_bytes.decode("gbk", errors="ignore")
        elif ext == ".pdf":
            pdf_res = extract_pdf_text(raw_bytes)
            if pdf_res.is_scanned:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="该 PDF 疑似扫描件（几乎无可选文字），请先转为文本或在 AI 视觉识题中处理",
                )
            md_text = pdf_res.text
        else:
            md_text = ""
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"文件转 Markdown 失败：{exc}") from exc

    return _save_or_dedup_material(
        db=db,
        user=current_user,
        subject=subject,
        title=title.strip() or Path(filename).stem,
        semester=semester,
        education_level=education_level,
        major=major,
        teacher_name=teacher_name,
        class_name=class_name,
        stage=stage,
        source_format=ext.lstrip("."),
        content_md=md_text,
    )


@router.post("/materials/text", status_code=status.HTTP_201_CREATED)
def create_community_material_text(
    payload: MaterialTextCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """直接粘贴 Markdown / 划重点文本分享到社区（支持自定义新建科目 + SHA-256 防冗余）。"""
    subject = _resolve_or_create_subject(db, current_user, payload.subject_id, payload.subject_name)

    return _save_or_dedup_material(
        db=db,
        user=current_user,
        subject=subject,
        title=payload.title,
        semester=payload.semester,
        education_level=payload.education_level,
        major=payload.major,
        teacher_name=payload.teacher_name,
        class_name=payload.class_name,
        stage=payload.stage,
        source_format="text",
        content_md=payload.content_md,
    )


@router.post("/materials/{material_id}/vote")
def vote_material(
    material_id: int,
    payload: MaterialVoteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """点赞 (+1) / 点踩 (-1) / 取消 (0)，自动更新社区众审状态（净赞≥3 精选，≤-3 折叠）。"""
    m = db.get(StudyMaterial, material_id)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="社区资料不存在")

    existing = db.scalar(
        select(MaterialVote).where(MaterialVote.material_id == m.id, MaterialVote.user_id == current_user.id)
    )
    if payload.value == 0:
        if existing is not None:
            db.delete(existing)
    elif existing is None:
        db.add(MaterialVote(material_id=m.id, user_id=current_user.id, value=payload.value))
    else:
        existing.value = payload.value

    db.flush()
    m.upvotes = int(
        db.scalar(
            select(func.count()).select_from(MaterialVote).where(MaterialVote.material_id == m.id, MaterialVote.value == 1)
        )
        or 0
    )
    m.downvotes = int(
        db.scalar(
            select(func.count()).select_from(MaterialVote).where(MaterialVote.material_id == m.id, MaterialVote.value == -1)
        )
        or 0
    )
    recompute_review_status(m)
    db.commit()
    db.refresh(m)

    return {
        "material_id": m.id,
        "my_vote": payload.value,
        "upvotes": m.upvotes,
        "downvotes": m.downvotes,
        "net_score": m.upvotes - m.downvotes,
        "review_status": m.review_status,
    }


@router.post("/materials/{material_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(
    material_id: int,
    payload: MaterialCommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """发表社区评议或楼中楼回复。"""
    m = db.get(StudyMaterial, material_id)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="社区资料不存在")

    if payload.parent_id is not None:
        parent = db.get(MaterialComment, payload.parent_id)
        if parent is None or parent.material_id != m.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="回复的父评论不存在")

    c = MaterialComment(
        material_id=m.id,
        user_id=current_user.id,
        parent_id=payload.parent_id,
        tag=payload.tag,
        content=payload.content.strip(),
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {
        "id": c.id,
        "material_id": c.material_id,
        "user_id": c.user_id,
        "author_name": current_user.nickname or current_user.username,
        "author_role": current_user.role,
        "parent_id": c.parent_id,
        "tag": c.tag,
        "content": c.content,
        "created_at": c.created_at,
        "replies": [],
    }


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    comment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.get(MaterialComment, comment_id)
    if c is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="评论不存在")
    if c.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能删除自己的评论")
    db.delete(c)
    db.commit()


@router.delete("/materials/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    m = db.get(StudyMaterial, material_id)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="社区资料不存在")
    if m.uploader_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能删除自己上传的资料")
    db.delete(m)
    db.commit()


@router.post("/materials/compare")
def compare_materials(
    payload: MaterialCompareRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """支持 2~10 份多班/跨层次社区资料聚合同频比对（同时向下兼容双份比对入参）。"""
    ids = list(dict.fromkeys(payload.material_ids))
    if not ids and payload.material_a_id and payload.material_b_id:
        ids = list(dict.fromkeys([payload.material_a_id, payload.material_b_id]))

    if len(ids) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请至少选择 2 份不同的资料进行比对")
    if len(ids) > 10:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="单次最多同时比对 10 份资料")

    mats_map = {m.id: m for m in db.scalars(select(StudyMaterial).where(StudyMaterial.id.in_(ids))).all()}
    materials = [mats_map[i] for i in ids if i in mats_map]
    if len(materials) < 2:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="所选资料不存在")

    multi_res = compare_multiple_materials(materials)

    # 保持旧双班字段兼容，方便 2 份比对也能直接读取 overlap_rate / common_count / scope_warning
    if len(materials) == 2:
        ma, mb = materials[0], materials[1]
        two_diff = compare_two_materials(ma.content_md, mb.content_md)
        scope_warning = ""
        if not multi_res["same_exam_scope"]:
            scope_warning = (
                f"注意：两份资料不属于同一同卷考纲域（A：{ma.semester}/{ma.education_level}/{ma.major} vs "
                f"B：{mb.semester}/{mb.education_level}/{mb.major}），试卷范围可能不同，重合度仅供参考！"
            )
        multi_res.update(
            {
                "scope_warning": scope_warning,
                "material_a": multi_res["materials"][0],
                "material_b": multi_res["materials"][1],
                **two_diff,
            }
        )
    else:
        multi_res["scope_warning"] = multi_res["scope_notice"]

    return multi_res


@router.post("/materials/{material_id}/extract-to-bank")
def extract_material_to_bank(
    material_id: int,
    payload: MaterialExtractRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """管理员一键将社区 Markdown 资料拆题入库（题目级相似度去重 + 自动写入考纲域提及频次）。"""
    m = db.get(StudyMaterial, material_id)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="社区资料不存在")

    parsed = parse_questions_from_text(m.content_md, source_group=m.title)
    if not parsed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="未能按常规题号从该 Markdown 中拆出题目（该资料可能是纯知识点笔记）",
        )

    job = ImportJob(
        subject_id=m.subject_id,
        user_id=admin.id,
        filename=f"community_{m.id}_{m.title}.md",
        file_type="md",
        method="rule",
        status="done",
        question_count=len(parsed),
        message="",
    )
    db.add(job)
    db.flush()

    created_count = 0
    dedup_linked_count = 0
    status_val = "published" if payload.auto_publish else "draft"

    # 收集该资料本身的考纲来源 + 所有去重合并的印证班级来源
    mention_sources = [
        {
            "semester": m.semester,
            "education_level": m.education_level,
            "major": m.major,
            "teacher_name": m.teacher_name,
            "class_name": m.class_name,
            "stage": m.stage,
        }
    ]
    for c in m.confirmations or []:
        mention_sources.append(
            {
                "semester": c.get("semester") or m.semester,
                "education_level": c.get("education_level") or m.education_level,
                "major": c.get("major") or m.major,
                "teacher_name": c.get("teacher_name") or m.teacher_name,
                "class_name": c.get("class_name") or "",
                "stage": c.get("stage") or m.stage,
            }
        )

    for pq in parsed:
        existing_q = find_similar_question(db, m.subject_id, pq.stem)
        if existing_q is not None:
            target_q = existing_q
            dedup_linked_count += 1
        else:
            target_q = Question(
                subject_id=m.subject_id,
                import_job_id=job.id,
                chapter=pq.chapter,
                type=pq.type,
                stem=pq.stem,
                options=pq.options,
                answer=pq.answer,
                explanation=pq.explanation,
                hint=pq.hint,
                source_group=pq.source_group,
                source_badge=pq.source_badge,
                origin="original",
                status=status_val,
            )
            db.add(target_q)
            db.flush()
            created_count += 1

        # 写入考纲域频次提及（避免同一资料重复提取刷频次）
        already_mentioned = db.scalar(
            select(QuestionMention.id).where(
                QuestionMention.question_id == target_q.id,
                QuestionMention.material_id == m.id,
            )
        )
        if already_mentioned is None:
            for src in mention_sources:
                db.add(
                    QuestionMention(
                        question_id=target_q.id,
                        material_id=m.id,
                        semester=src["semester"],
                        education_level=src["education_level"],
                        major=src["major"],
                        teacher_name=src["teacher_name"],
                        class_name=src["class_name"],
                        stage=src["stage"],
                    )
                )

    job.message = f"新入库 {created_count} 题，命中已有题去重并累计考纲频次 {dedup_linked_count} 题"
    m.extracted_job_id = job.id
    db.commit()

    return {
        "job_id": job.id,
        "total_parsed": len(parsed),
        "created_count": created_count,
        "dedup_linked_count": dedup_linked_count,
        "message": job.message,
    }


@router.get("/materials/{material_id}/download-md")
def download_material_md(
    material_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """任意登录学生均可一键下载社区资料的标准化 Markdown 文件。"""
    m = db.get(StudyMaterial, material_id)
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="社区资料不存在")

    header = (
        f"# {m.title}\n\n"
        f"> 学期：{m.semester} ｜ 层次：{m.education_level} ｜ 专业：{m.major} ｜ "
        f"教师：{m.teacher_name or '未填'} ｜ 班级：{m.class_name or '未填'} ｜ 阶段：{m.stage}\n\n---\n\n"
    )
    full_md = header + (m.content_md or "")
    encoded_name = quote(f"{m.title}.md")
    return Response(
        content=full_md.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=\"material.md\"; filename*=UTF-8''{encoded_name}"
        },
    )
