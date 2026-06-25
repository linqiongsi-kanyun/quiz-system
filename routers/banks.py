import os
import uuid
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete
from database import get_db
from models import QuestionBank, Question, KnowledgeBase
from schemas import BankCreate, BankOut
from routers.auth import get_current_admin
from services.doc_parser import parse_questions_from_excel, parse_questions_from_text, extract_text_from_file
from config import UPLOAD_DIR, ALLOWED_EXTENSIONS

router = APIRouter(prefix="/api/banks", tags=["题库管理"])

@router.get("", response_model=list[BankOut])
async def list_banks(db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(QuestionBank).order_by(QuestionBank.created_at.desc()))
    banks = result.scalars().all()
    out = []
    for b in banks:
        cnt = await db.execute(select(func.count()).where(Question.bank_id == b.id))
        out.append(BankOut(
            id=b.id, name=b.name, description=b.description,
            knowledge_base_id=b.knowledge_base_id,
            created_at=b.created_at, question_count=cnt.scalar() or 0
        ))
    return out

@router.post("", response_model=BankOut)
async def create_bank(body: BankCreate, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    bank = QuestionBank(name=body.name, description=body.description, knowledge_base_id=body.knowledge_base_id)
    db.add(bank)
    await db.commit()
    await db.refresh(bank)
    return BankOut(id=bank.id, name=bank.name, description=bank.description,
                   knowledge_base_id=bank.knowledge_base_id, created_at=bank.created_at, question_count=0)

@router.delete("/{bank_id}")
async def delete_bank(bank_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(QuestionBank).where(QuestionBank.id == bank_id))
    bank = result.scalar_one_or_none()
    if not bank:
        raise HTTPException(404, "题库不存在")
    await db.delete(bank)
    await db.commit()
    return {"message": "删除成功"}

@router.post("/{bank_id}/import-excel")
async def import_from_excel(
    bank_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_admin)
):
    result = await db.execute(select(QuestionBank).where(QuestionBank.id == bank_id))
    if not result.scalar_one_or_none():
        raise HTTPException(404, "题库不存在")
    
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".xlsx", ".xls"):
        raise HTTPException(400, "请上传Excel文件(.xlsx/.xls)")
    
    tmp_path = str(UPLOAD_DIR / f"tmp_{uuid.uuid4().hex}{ext}")
    with open(tmp_path, "wb") as f:
        f.write(await file.read())
    
    try:
        questions = parse_questions_from_excel(tmp_path, bank_id)
        for q in questions:
            question = Question(**q)
            db.add(question)
        await db.commit()
        return {"message": f"成功导入 {len(questions)} 道题目", "count": len(questions)}
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

@router.post("/{bank_id}/import-doc")
async def import_from_doc(
    bank_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_admin)
):
    result = await db.execute(select(QuestionBank).where(QuestionBank.id == bank_id))
    if not result.scalar_one_or_none():
        raise HTTPException(404, "题库不存在")
    
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".txt", ".docx", ".doc", ".pdf"):
        raise HTTPException(400, "支持 .txt .docx .doc .pdf")
    
    tmp_path = str(UPLOAD_DIR / f"tmp_{uuid.uuid4().hex}{ext}")
    with open(tmp_path, "wb") as f:
        f.write(await file.read())
    
    try:
        text = await extract_text_from_file(tmp_path)
        questions = parse_questions_from_text(text, bank_id)
        for q in questions:
            question = Question(**q)
            db.add(question)
        await db.commit()
        return {"message": f"成功导入 {len(questions)} 道题目", "count": len(questions), "text_preview": text[:500]}
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

@router.get("/{bank_id}/export-template")
async def download_template(_=Depends(get_current_admin)):
    """下载Excel导入模板"""
    import pandas as pd
    from fastapi.responses import StreamingResponse
    import io
    
    df = pd.DataFrame([
        {
            "类型": "单选题", "题目": "示例单选题：以下哪项正确？",
            "选项A": "选项内容A", "选项B": "选项内容B", "选项C": "选项内容C", "选项D": "选项内容D",
            "答案": "A", "解析": "因为A是正确的", "考点出处": "第一章第一节", "难度": 2
        },
        {
            "类型": "多选题", "题目": "示例多选题：以下哪些正确？",
            "选项A": "选项内容A", "选项B": "选项内容B", "选项C": "选项内容C", "选项D": "选项内容D",
            "答案": "A,C", "解析": "A和C都正确", "考点出处": "第一章第二节", "难度": 3
        },
        {
            "类型": "判断题", "题目": "示例判断题：这个说法是正确的。",
            "选项A": "", "选项B": "", "选项C": "", "选项D": "",
            "答案": "True", "解析": "该说法正确，因为...", "考点出处": "第二章", "难度": 1
        },
    ])
    
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='题目')
    output.seek(0)
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=题目导入模板.xlsx"}
    )
