import random
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime
from database import get_db
from models import Exam, Question, ExamSession
from schemas import StartQuizRequest, SubmitAnswerRequest, FinishQuizRequest

router = APIRouter(prefix="/api/quiz", tags=["答题"])

@router.post("/start")
async def start_quiz(exam_id: int, body: StartQuizRequest, request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Exam).where(Exam.id == exam_id, Exam.is_active == True))
    exam = result.scalar_one_or_none()
    if not exam:
        raise HTTPException(404, "考试不存在或已关闭")
    
    # 验证码校验
    if exam.access_code_enabled:
        if body.access_code.upper() != exam.access_code.upper():
            raise HTTPException(403, "验证码错误，请重新输入")
    
    # 获取题目
    q_result = await db.execute(select(Question).where(Question.bank_id == exam.bank_id))
    all_questions = q_result.scalars().all()
    
    if not all_questions:
        raise HTTPException(400, "该题库暂无题目")
    
    if exam.randomize:
        random.shuffle(all_questions)
    
    selected = all_questions
    if exam.question_count > 0 and exam.question_count < len(all_questions):
        selected = all_questions[:exam.question_count]
    
    question_order = [q.id for q in selected]
    ip = request.client.host if request.client else ""
    
    session = ExamSession(
        exam_id=exam_id,
        participant_name=body.participant_name,
        participant_id=body.participant_id,
        question_order=question_order,
        answers={},
        ip_address=ip,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    
    # 返回题目（隐藏答案和解析）
    questions_out = []
    for q in selected:
        questions_out.append({
            "id": q.id,
            "type": q.type,
            "content": q.content,
            "options": q.options,
            "difficulty": q.difficulty,
        })
    
    return {
        "session_id": session.id,
        "exam": {
            "id": exam.id, "title": exam.title, "description": exam.description,
            "time_limit": exam.time_limit, "show_answer_after": exam.show_answer_after,
            "show_analysis": exam.show_analysis,
        },
        "questions": questions_out,
        "total": len(questions_out),
    }

@router.post("/submit-answer")
async def submit_answer(body: SubmitAnswerRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ExamSession).where(ExamSession.id == body.session_id))
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(404, "答题会话不存在")
    if session.is_finished:
        raise HTTPException(400, "该次考试已结束")
    
    # 保存答案
    answers = dict(session.answers or {})
    answers[str(body.question_id)] = body.answer
    session.answers = answers
    await db.commit()
    
    # 获取考试设置
    exam_result = await db.execute(select(Exam).where(Exam.id == session.exam_id))
    exam = exam_result.scalar_one_or_none()
    
    if not exam or not exam.show_answer_after:
        return {"saved": True}
    
    # 返回答案和解析
    q_result = await db.execute(select(Question).where(Question.id == body.question_id))
    q = q_result.scalar_one_or_none()
    if not q:
        return {"saved": True}
    
    # 判断是否正确
    correct = _check_answer(q.type, body.answer, q.answer)
    
    return {
        "saved": True,
        "is_correct": correct,
        "correct_answer": q.answer,
        "explanation": q.explanation if exam.show_analysis else "",
        "knowledge_point": q.knowledge_point,
    }

@router.post("/finish")
async def finish_quiz(body: FinishQuizRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ExamSession).where(ExamSession.id == body.session_id))
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(404, "答题会话不存在")
    if session.is_finished:
        return {"message": "已完成"}
    
    # 获取所有题目
    q_ids = session.question_order or []
    q_result = await db.execute(select(Question).where(Question.id.in_(q_ids)))
    questions = {q.id: q for q in q_result.scalars().all()}
    
    answers = session.answers or {}
    correct_count = 0
    wrong_ids = []
    detail_list = []
    
    for q_id in q_ids:
        q = questions.get(q_id)
        if not q:
            continue
        user_ans = answers.get(str(q_id), [])
        correct = _check_answer(q.type, user_ans, q.answer)
        if correct:
            correct_count += 1
        else:
            wrong_ids.append(q_id)
        detail_list.append({
            "id": q.id, "type": q.type, "content": q.content,
            "options": q.options, "user_answer": user_ans,
            "correct_answer": q.answer, "is_correct": correct,
            "explanation": q.explanation, "knowledge_point": q.knowledge_point,
            "difficulty": q.difficulty,
        })
    
    total = len(q_ids)
    score = round(correct_count / total * 100, 1) if total > 0 else 0
    
    session.is_finished = True
    session.finished_at = datetime.utcnow()
    session.score = score
    session.total_score = 100.0
    session.correct_count = correct_count
    session.wrong_count = total - correct_count
    session.time_spent = body.time_spent
    await db.commit()
    
    exam_result = await db.execute(select(Exam).where(Exam.id == session.exam_id))
    exam = exam_result.scalar_one_or_none()
    
    return {
        "session_id": session.id,
        "score": score,
        "total": total,
        "correct_count": correct_count,
        "wrong_count": total - correct_count,
        "pass_score": exam.pass_score if exam else 60,
        "is_passed": score >= (exam.pass_score if exam else 60),
        "time_spent": body.time_spent,
        "details": detail_list,
        "wrong_ids": wrong_ids,
    }

@router.get("/session/{session_id}/result")
async def get_result(session_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ExamSession).where(ExamSession.id == session_id))
    session = result.scalar_one_or_none()
    if not session or not session.is_finished:
        raise HTTPException(404, "结果不存在")
    
    q_ids = session.question_order or []
    q_result = await db.execute(select(Question).where(Question.id.in_(q_ids)))
    questions = {q.id: q for q in q_result.scalars().all()}
    answers = session.answers or {}
    
    detail_list = []
    for q_id in q_ids:
        q = questions.get(q_id)
        if not q:
            continue
        user_ans = answers.get(str(q_id), [])
        correct = _check_answer(q.type, user_ans, q.answer)
        detail_list.append({
            "id": q.id, "type": q.type, "content": q.content,
            "options": q.options, "user_answer": user_ans,
            "correct_answer": q.answer, "is_correct": correct,
            "explanation": q.explanation, "knowledge_point": q.knowledge_point,
            "difficulty": q.difficulty,
        })
    
    exam_result = await db.execute(select(Exam).where(Exam.id == session.exam_id))
    exam = exam_result.scalar_one_or_none()
    
    return {
        "session_id": session.id,
        "score": session.score,
        "total": len(q_ids),
        "correct_count": session.correct_count,
        "wrong_count": session.wrong_count,
        "pass_score": exam.pass_score if exam else 60,
        "is_passed": session.score >= (exam.pass_score if exam else 60),
        "time_spent": session.time_spent,
        "details": detail_list,
    }

@router.get("/exam-info/{exam_id}")
async def get_exam_info(exam_id: int, db: AsyncSession = Depends(get_db)):
    """获取考试基本信息（不需要登录）"""
    result = await db.execute(select(Exam).where(Exam.id == exam_id, Exam.is_active == True))
    exam = result.scalar_one_or_none()
    if not exam:
        raise HTTPException(404, "考试不存在或已关闭")
    
    q_count = await db.execute(select(Question).where(Question.bank_id == exam.bank_id))
    actual_count = len(q_count.scalars().all())
    display_count = exam.question_count if exam.question_count > 0 else actual_count
    
    return {
        "id": exam.id, "title": exam.title, "description": exam.description,
        "time_limit": exam.time_limit, "pass_score": exam.pass_score,
        "question_count": display_count, "need_code": exam.access_code_enabled,
    }

def _expand_answer(ans: list) -> set:
    """把答案列表展开成字母集合，修复 ['AC'] / ['A,C'] 等合并写法"""
    import re
    result = set()
    for a in ans:
        a = str(a).strip().upper()
        # 纯字母连写如 "ABC"
        if re.match(r'^[A-E]{2,}$', a):
            result.update(list(a))
        # 逗号/顿号/空格分隔
        elif re.search(r'[,，、\s/]+', a):
            for x in re.split(r'[,，、\s/]+', a):
                x = x.strip().upper()
                if x:
                    result.add(x)
        else:
            result.add(a)
    return result

def _check_answer(q_type: str, user_ans: list, correct_ans: list) -> bool:
    if not user_ans:
        return False
    if q_type == "judge":
        u = str(user_ans[0]).lower()
        c = str(correct_ans[0]).lower()
        u = "true" if u in ("true", "对", "正确", "是", "t", "yes") else "false"
        c = "true" if c in ("true", "对", "正确", "是", "t", "yes") else "false"
        return u == c
    elif q_type == "single":
        u_set = _expand_answer(user_ans)
        c_set = _expand_answer(correct_ans)
        return len(u_set) == 1 and u_set == c_set
    elif q_type == "multiple":
        # 双方都展开再比较，防止 ["AC"] vs ["A","C"] 判断失败
        return _expand_answer(user_ans) == _expand_answer(correct_ans)
    return False
