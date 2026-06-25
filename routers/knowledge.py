import os
import uuid
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from database import get_db
from models import KnowledgeBase, Question
from schemas import KnowledgeBaseCreate, KnowledgeBaseOut
from routers.auth import get_current_admin
from services.doc_parser import extract_text_from_file
from config import UPLOAD_DIR, ALLOWED_EXTENSIONS

router = APIRouter(prefix="/api/knowledge", tags=["知识库"])

@router.get("", response_model=list[KnowledgeBaseOut])
async def list_knowledge_bases(db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(KnowledgeBase).order_by(KnowledgeBase.created_at.desc()))
    return result.scalars().all()

@router.post("", response_model=KnowledgeBaseOut)
async def create_knowledge_base(
    name: str = Form(...),
    description: str = Form(""),
    file: UploadFile = File(None),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_admin)
):
    file_path = ""
    file_name = ""
    content = ""
    
    if file and file.filename:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(400, f"不支持的文件格式: {ext}")
        unique_name = f"{uuid.uuid4().hex}{ext}"
        save_path = str(UPLOAD_DIR / unique_name)
        with open(save_path, "wb") as f:
            data = await file.read()
            f.write(data)
        file_path = save_path
        file_name = file.filename
        content = await extract_text_from_file(save_path)
    
    kb = KnowledgeBase(name=name, description=description, file_path=file_path, file_name=file_name, content=content)
    db.add(kb)
    await db.commit()
    await db.refresh(kb)
    return kb

@router.get("/{kb_id}/content")
async def get_knowledge_content(kb_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = result.scalar_one_or_none()
    if not kb:
        raise HTTPException(404, "知识库不存在")
    return {"id": kb.id, "name": kb.name, "content": kb.content[:2000] + "..." if len(kb.content) > 2000 else kb.content}

@router.delete("/{kb_id}")
async def delete_knowledge_base(kb_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_admin)):
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = result.scalar_one_or_none()
    if not kb:
        raise HTTPException(404, "知识库不存在")
    if kb.file_path and os.path.exists(kb.file_path):
        os.remove(kb.file_path)
    await db.delete(kb)
    await db.commit()
    return {"message": "删除成功"}
