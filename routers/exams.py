import random
import string
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from database import get_db
from models import Exam, QuestionBank, Question, ExamSession
from schemas import ExamCreate, ExamUpdate, ExamOut
from routers.auth import get_current_admin

router = APIRouter(prefix="/api/exams", tags=["考试管理"])

def gen_access_code(length=6):
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))

@router.get("", response_model=list[ExamOut])
async def list_exams(db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(Exam).order_by(Exam.created_at.desc()))
    return result.scalars().all()

@router.post("", response_model=ExamOut)
async def create_exam(body: ExamCreate, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(QuestionBank).where(QuestionBank.id == body.bank_id))
    if not result.scalar_one_or_none():
        raise HTTPException(404, "题库不存在")
    
    exam = Exam(
        title=body.title, bank_id=body.bank_id, description=body.description,
        time_limit=body.time_limit, pass_score=body.pass_score,
        question_count=body.question_count, show_answer_after=body.show_answer_after,
        show_analysis=body.show_analysis, randomize=body.randomize,
        access_code=gen_access_code(), access_code_enabled=body.access_code_enabled,
    )
    db.add(exam)
    await db.commit()
    await db.refresh(exam)
    return exam

@router.put("/{exam_id}", response_model=ExamOut)
async def update_exam(exam_id: int, body: ExamUpdate, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(Exam).where(Exam.id == exam_id))
    exam = result.scalar_one_or_none()
    if not exam:
        raise HTTPException(404, "考试不存在")
    for k, v in body.dict(exclude_none=True).items():
        setattr(exam, k, v)
    await db.commit()
    await db.refresh(exam)
    return exam

@router.post("/{exam_id}/regenerate-code", response_model=ExamOut)
async def regenerate_code(exam_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(Exam).where(Exam.id == exam_id))
    exam = result.scalar_one_or_none()
    if not exam:
        raise HTTPException(404, "考试不存在")
    exam.access_code = gen_access_code()
    await db.commit()
    await db.refresh(exam)
    return exam

@router.delete("/{exam_id}")
async def delete_exam(exam_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(Exam).where(Exam.id == exam_id))
    exam = result.scalar_one_or_none()
    if not exam:
        raise HTTPException(404, "考试不存在")
    await db.delete(exam)
    await db.commit()
    return {"message": "删除成功"}

@router.get("/{exam_id}/stats")
async def exam_stats(exam_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(Exam).where(Exam.id == exam_id))
    exam = result.scalar_one_or_none()
    if not exam:
        raise HTTPException(404, "考试不存在")
    
    sessions = await db.execute(select(ExamSession).where(
        ExamSession.exam_id == exam_id, ExamSession.is_finished == True
    ))
    sessions = sessions.scalars().all()
    
    if not sessions:
        return {"total": 0, "avg_score": 0, "pass_rate": 0, "sessions": []}
    
    avg_score = sum(s.score for s in sessions) / len(sessions)
    pass_count = sum(1 for s in sessions if s.score >= exam.pass_score)
    
    return {
        "total": len(sessions),
        "avg_score": round(avg_score, 1),
        "pass_rate": round(pass_count / len(sessions) * 100, 1),
        "sessions": [
            {
                "id": s.id, "name": s.participant_name, "participant_id": s.participant_id,
                "score": s.score, "correct": s.correct_count, "wrong": s.wrong_count,
                "time_spent": s.time_spent, "finished_at": s.finished_at,
            }
            for s in sessions
        ]
    }
