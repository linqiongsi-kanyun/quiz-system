import json
import re
from typing import List, Dict, Optional
from config import OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL


def _normalize_answer(answer_raw, q_type: str) -> List[str]:
    """
    统一规范化答案格式，修复 AI 可能返回的各种写法：
      单选/多选: "A" / "AC" / "A,C" / "A、C" / ["AC"] / ["A","C"] 均正确处理
      判断:      "True"/"False"/"对"/"错" 等统一为 ["True"] / ["False"]
    """
    if q_type == "judge":
        raw = str(answer_raw[0] if isinstance(answer_raw, list) else answer_raw).strip()
        return ["True"] if raw.lower() in ("true", "对", "正确", "t", "yes", "是", "√") else ["False"]

    # 先拿到原始列表
    if isinstance(answer_raw, list):
        parts = answer_raw
    else:
        parts = [str(answer_raw)]

    result = []
    for p in parts:
        p = str(p).strip().upper()
        # 拆分 "AC" -> ["A","C"]，"A,C" -> ["A","C"]，"A、C" -> ["A","C"]
        if len(p) > 1 and re.match(r'^[A-E]+$', p):
            result.extend(list(p))          # "ABCD" -> ["A","B","C","D"]
        elif re.search(r'[,，、\s/]+', p):
            result.extend(re.split(r'[,，、\s/]+', p))
        else:
            result.append(p)

    # 去重、过滤空值、只保留合法选项字母
    seen = set()
    cleaned = []
    for x in result:
        x = x.strip().upper()
        if x and x not in seen and re.match(r'^[A-E]$', x):
            seen.add(x)
            cleaned.append(x)
    return sorted(cleaned) if cleaned else ["A"]


async def generate_questions_by_ai(
    text: str,
    single_count: int = 5,
    multiple_count: int = 3,
    judge_count: int = 2,
    difficulty: int = 2,
    focus_points: str = "",
    bank_id: int = 0,
) -> List[Dict]:
    """调用AI生成题目"""
    if not OPENAI_API_KEY:
        return []

    diff_map = {1: "简单", 2: "中等", 3: "较难", 4: "困难", 5: "专家"}
    diff_label = diff_map.get(difficulty, "中等")
    focus_hint = f"\n重点考查方向：{focus_points}" if focus_points else ""

    # 限制文本长度避免 token 超限
    if len(text) > 8000:
        text = text[:8000] + "\n...(内容已截断)"

    prompt = f"""你是一位专业的题库出题专家。请严格根据以下【文档内容】出题，禁止引入文档中没有出现过的概念、数字、术语或案例。

【文档内容】
{text}
{focus_hint}

【出题要求】
- 单选题：{single_count} 道（每题恰好 1 个正确答案）
- 多选题：{multiple_count} 道（每题 2-4 个正确答案，答案数组必须包含多个独立元素）
- 判断题：{judge_count} 道
- 难度：{diff_label}
- ⚠️ 所有题目内容、选项、解析中出现的数字/定义/分类，必须与文档完全一致，不得凭空捏造

【多选题答案格式特别说明】
多选题 answer 字段必须是包含多个独立字母的数组，例如：
  正确：["A", "B", "D"]
  错误：["ABD"] 或 ["A,B,D"] 或 "ABD"

【输出格式】只输出 JSON 数组，不要任何其他文字和 markdown 代码块：
[
  {{
    "type": "single",
    "content": "题目内容",
    "options": [
      {{"key": "A", "text": "选项A内容"}},
      {{"key": "B", "text": "选项B内容"}},
      {{"key": "C", "text": "选项C内容"}},
      {{"key": "D", "text": "选项D内容"}}
    ],
    "answer": ["B"],
    "explanation": "详细解析，引用文档原文说明理由",
    "knowledge_point": "出处（精确到文档章节/条款）",
    "difficulty": {difficulty}
  }},
  {{
    "type": "multiple",
    "content": "题目内容",
    "options": [
      {{"key": "A", "text": "选项A内容"}},
      {{"key": "B", "text": "选项B内容"}},
      {{"key": "C", "text": "选项C内容"}},
      {{"key": "D", "text": "选项D内容"}}
    ],
    "answer": ["A", "C", "D"],
    "explanation": "详细解析",
    "knowledge_point": "出处",
    "difficulty": {difficulty}
  }},
  {{
    "type": "judge",
    "content": "陈述句（考生判断对错）",
    "options": [],
    "answer": ["True"],
    "explanation": "详细解析",
    "knowledge_point": "出处",
    "difficulty": {difficulty}
  }}
]"""

    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)

        response = await client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,   # 降低随机性，减少 AI 自由发挥
            max_tokens=4000,
        )

        content = response.choices[0].message.content.strip()
        # 清理 markdown 代码块
        content = re.sub(r'^```(?:json)?\s*', '', content, flags=re.MULTILINE)
        content = re.sub(r'\s*```\s*$', '', content, flags=re.MULTILINE)
        content = content.strip()

        questions_raw = json.loads(content)
        questions = []
        for q in questions_raw:
            q_type = q.get("type", "single")
            q["bank_id"] = bank_id
            # 统一规范化答案（修复多选合并写法）
            raw_ans = q.get("answer", ["A"])
            q["answer"] = _normalize_answer(raw_ans, q_type)
            if not isinstance(q.get("options"), list):
                q["options"] = []
            questions.append(q)
            print(f"  [{q_type}] 答案规范化: {raw_ans} -> {q['answer']}")
        return questions

    except json.JSONDecodeError as e:
        print(f"AI返回JSON解析失败: {e}\n原始内容前500字: {content[:500]}")
        return []
    except Exception as e:
        print(f"AI生成题目失败: {e}")
        return []
