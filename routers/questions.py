from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional
from database import get_db
from models import Question, QuestionBank, KnowledgeBase
from schemas import QuestionCreate, QuestionUpdate, QuestionOut, AIGenerateRequest
from routers.auth import get_current_admin
from services.ai_service import generate_questions_by_ai

router = APIRouter(prefix="/api/questions", tags=["题目管理"])

@router.get("", response_model=list[QuestionOut])
async def list_questions(
    bank_id: Optional[int] = Query(None),
    q_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_admin)
):
    stmt = select(Question)
    if bank_id:
        stmt = stmt.where(Question.bank_id == bank_id)
    if q_type:
        stmt = stmt.where(Question.type == q_type)
    stmt = stmt.order_by(Question.created_at.desc()).offset((page-1)*page_size).limit(page_size)
    result = await db.execute(stmt)
    return result.scalars().all()

@router.get("/count")
async def count_questions(
    bank_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_admin)
):
    stmt = select(func.count()).select_from(Question)
    if bank_id:
        stmt = stmt.where(Question.bank_id == bank_id)
    result = await db.execute(stmt)
    return {"count": result.scalar() or 0}

@router.post("", response_model=QuestionOut)
async def create_question(body: QuestionCreate, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    q = Question(
        bank_id=body.bank_id, type=body.type, content=body.content,
        options=[o.dict() for o in body.options], answer=body.answer,
        explanation=body.explanation, knowledge_point=body.knowledge_point,
        difficulty=body.difficulty
    )
    db.add(q)
    await db.commit()
    await db.refresh(q)
    return q

@router.put("/{q_id}", response_model=QuestionOut)
async def update_question(q_id: int, body: QuestionUpdate, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(Question).where(Question.id == q_id))
    q = result.scalar_one_or_none()
    if not q:
        raise HTTPException(404, "题目不存在")
    for k, v in body.dict(exclude_none=True).items():
        if k == "options":
            v = [o if isinstance(o, dict) else o.dict() for o in v]
        setattr(q, k, v)
    await db.commit()
    await db.refresh(q)
    return q

@router.delete("/{q_id}")
async def delete_question(q_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(Question).where(Question.id == q_id))
    q = result.scalar_one_or_none()
    if not q:
        raise HTTPException(404, "题目不存在")
    await db.delete(q)
    await db.commit()
    return {"message": "删除成功"}

@router.post("/ai-generate")
async def ai_generate(body: AIGenerateRequest, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    from config import OPENAI_API_KEY
    if not OPENAI_API_KEY:
        raise HTTPException(400, "未配置AI接口密钥，请在环境变量中设置 OPENAI_API_KEY")
    
    text = body.custom_text
    if not text and body.knowledge_base_id:
        result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == body.knowledge_base_id))
        kb = result.scalar_one_or_none()
        if kb:
            text = kb.content
    
    if not text:
        raise HTTPException(400, "请提供文本内容或选择知识库")
    
    questions_data = await generate_questions_by_ai(
        text=text,
        single_count=body.single_count,
        multiple_count=body.multiple_count,
        judge_count=body.judge_count,
        difficulty=body.difficulty,
        focus_points=body.focus_points,
        bank_id=body.bank_id,
    )
    
    if not questions_data:
        raise HTTPException(500, "AI生成失败，请检查API配置或稍后重试")
    
    saved = []
    for qd in questions_data:
        q = Question(
            bank_id=qd.get("bank_id", body.bank_id),
            type=qd.get("type", "single"),
            content=qd.get("content", ""),
            options=qd.get("options", []),
            answer=qd.get("answer", []),
            explanation=qd.get("explanation", ""),
            knowledge_point=qd.get("knowledge_point", ""),
            difficulty=qd.get("difficulty", body.difficulty),
        )
        db.add(q)
        saved.append(q)
    await db.commit()
    return {"message": f"AI成功生成并保存 {len(saved)} 道题目", "count": len(saved)}
