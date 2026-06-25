import re
import json
from pathlib import Path
from typing import List, Dict, Optional

async def extract_text_from_file(file_path: str) -> str:
    """从各种格式文件中提取文本"""
    path = Path(file_path)
    ext = path.suffix.lower()
    try:
        if ext == ".txt":
            return path.read_text(encoding="utf-8", errors="ignore")
        elif ext == ".pdf":
            return _extract_pdf(file_path)
        elif ext in (".docx", ".doc"):
            return _extract_docx(file_path)
        elif ext in (".xlsx", ".xls"):
            return _extract_excel(file_path)
        else:
            return ""
    except Exception as e:
        print(f"文件解析错误: {e}")
        return ""

def _extract_pdf(path: str) -> str:
    try:
        import pdfplumber
        text = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text.append(t)
        return "\n".join(text)
    except Exception:
        try:
            import PyPDF2
            text = []
            with open(path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    text.append(page.extract_text() or "")
            return "\n".join(text)
        except Exception as e:
            return f"PDF解析失败: {e}"

def _extract_docx(path: str) -> str:
    from docx import Document
    doc = Document(path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    # 也提取表格内容
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                paragraphs.append(row_text)
    return "\n".join(paragraphs)

def _extract_excel(path: str) -> str:
    import pandas as pd
    text = []
    xl = pd.ExcelFile(path)
    for sheet in xl.sheet_names:
        df = xl.parse(sheet)
        text.append(f"[Sheet: {sheet}]")
        text.append(df.to_string(index=False))
    return "\n".join(text)

def parse_questions_from_excel(file_path: str, bank_id: int) -> List[Dict]:
    """
    从Excel批量导入题目
    Excel格式：type | content | optionA | optionB | optionC | optionD | answer | explanation | knowledge_point | difficulty
    """
    import pandas as pd
    questions = []
    df = pd.read_excel(file_path)
    df.columns = [str(c).strip() for c in df.columns]
    
    col_map = {
        "type": ["类型", "type", "题型"],
        "content": ["题目", "content", "题目内容"],
        "optionA": ["选项A", "A", "optionA", "option_a"],
        "optionB": ["选项B", "B", "optionB", "option_b"],
        "optionC": ["选项C", "C", "optionC", "option_c"],
        "optionD": ["选项D", "D", "optionD", "option_d"],
        "optionE": ["选项E", "E", "optionE", "option_e"],
        "answer": ["答案", "answer", "正确答案"],
        "explanation": ["解析", "explanation", "答案解析"],
        "knowledge_point": ["考点", "knowledge_point", "考点出处", "知识点"],
        "difficulty": ["难度", "difficulty"],
    }
    
    def find_col(key):
        for alias in col_map.get(key, []):
            if alias in df.columns:
                return alias
        return None

    type_map = {
        "单选": "single", "单选题": "single", "single": "single",
        "多选": "multiple", "多选题": "multiple", "multiple": "multiple",
        "判断": "judge", "判断题": "judge", "judge": "judge",
        "true/false": "judge",
    }

    for _, row in df.iterrows():
        try:
            q_type_raw = str(row.get(find_col("type") or "", "single")).strip().lower()
            q_type = type_map.get(q_type_raw, "single")
            content = str(row.get(find_col("content") or "", "")).strip()
            if not content or content == "nan":
                continue

            options = []
            if q_type in ("single", "multiple"):
                for key in ["A", "B", "C", "D", "E"]:
                    col = find_col(f"option{key}")
                    val = str(row.get(col or "", "")).strip() if col else ""
                    if val and val != "nan":
                        options.append({"key": key, "text": val})

            answer_raw = str(row.get(find_col("answer") or "", "")).strip().upper()
            if q_type == "judge":
                if answer_raw in ("TRUE", "对", "T", "正确", "√", "YES", "是"):
                    answer = ["True"]
                else:
                    answer = ["False"]
            else:
                answer = [a.strip() for a in re.split(r"[,，、\s]+", answer_raw) if a.strip()]

            explanation = str(row.get(find_col("explanation") or "", "")).strip()
            knowledge_point = str(row.get(find_col("knowledge_point") or "", "")).strip()
            difficulty = int(row.get(find_col("difficulty") or 2, 2) or 2)

            questions.append({
                "bank_id": bank_id,
                "type": q_type,
                "content": content,
                "options": options,
                "answer": answer,
                "explanation": "" if explanation == "nan" else explanation,
                "knowledge_point": "" if knowledge_point == "nan" else knowledge_point,
                "difficulty": max(1, min(5, difficulty)),
            })
        except Exception as e:
            print(f"解析行错误: {e}")
            continue
    return questions

def parse_questions_from_text(text: str, bank_id: int) -> List[Dict]:
    """尝试从纯文本中解析题目（结构化格式）"""
    questions = []
    # 按题目分割（1. 2. 一、二、等）
    blocks = re.split(r'\n(?=\d+[\.、．]\s)', text)
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        try:
            q = _parse_single_question_block(block, bank_id)
            if q:
                questions.append(q)
        except Exception:
            continue
    return questions

def _parse_single_question_block(block: str, bank_id: int) -> Optional[Dict]:
    lines = [l.strip() for l in block.split('\n') if l.strip()]
    if not lines:
        return None
    
    content_lines = []
    options = []
    answer = []
    explanation = ""
    
    for line in lines:
        if re.match(r'^[A-E][\.、．]\s', line):
            key = line[0]
            text = line[2:].strip()
            options.append({"key": key, "text": text})
        elif re.match(r'^答案[：:]\s*', line):
            ans_raw = re.sub(r'^答案[：:]\s*', '', line).strip().upper()
            answer = [a for a in re.split(r'[,，、\s]+', ans_raw) if a]
        elif re.match(r'^解析[：:]\s*', line):
            explanation = re.sub(r'^解析[：:]\s*', '', line).strip()
        else:
            # 去掉开头编号
            clean = re.sub(r'^\d+[\.、．]\s*', '', line)
            content_lines.append(clean)
    
    content = "\n".join(content_lines).strip()
    if not content:
        return None
    
    # 判断题型
    if not options:
        q_type = "judge"
        if not answer:
            answer = ["True"]
    elif len(answer) > 1:
        q_type = "multiple"
    else:
        q_type = "single"
    
    return {
        "bank_id": bank_id,
        "type": q_type,
        "content": content,
        "options": options,
        "answer": answer,
        "explanation": explanation,
        "knowledge_point": "",
        "difficulty": 2,
    }
