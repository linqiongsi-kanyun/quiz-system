from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime

# ---- Auth ----
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class AdminLogin(BaseModel):
    username: str
    password: str

# ---- KnowledgeBase ----
class KnowledgeBaseCreate(BaseModel):
    name: str
    description: str = ""

class KnowledgeBaseOut(BaseModel):
    id: int
    name: str
    description: str
    file_name: str
    created_at: datetime
    class Config: from_attributes = True

# ---- Question ----
class OptionItem(BaseModel):
    key: str
    text: str

class QuestionCreate(BaseModel):
    bank_id: int
    type: str  # single / multiple / judge
    content: str
    options: List[OptionItem] = []
    answer: List[str]
    explanation: str = ""
    knowledge_point: str = ""
    difficulty: int = 2

class QuestionUpdate(BaseModel):
    type: Optional[str] = None
    content: Optional[str] = None
    options: Optional[List[OptionItem]] = None
    answer: Optional[List[str]] = None
    explanation: Optional[str] = None
    knowledge_point: Optional[str] = None
    difficulty: Optional[int] = None

class QuestionOut(BaseModel):
    id: int
    bank_id: int
    type: str
    content: str
    options: List[Dict]
    answer: List[str]
    explanation: str
    knowledge_point: str
    difficulty: int
    created_at: datetime
    class Config: from_attributes = True

# ---- QuestionBank ----
class BankCreate(BaseModel):
    name: str
    description: str = ""
    knowledge_base_id: Optional[int] = None

class BankOut(BaseModel):
    id: int
    name: str
    description: str
    knowledge_base_id: Optional[int]
    created_at: datetime
    question_count: int = 0
    class Config: from_attributes = True

# ---- Exam ----
class ExamCreate(BaseModel):
    title: str
    bank_id: int
    description: str = ""
    time_limit: int = 0
    pass_score: float = 60.0
    question_count: int = 0
    show_answer_after: bool = True
    show_analysis: bool = True
    randomize: bool = False
    access_code_enabled: bool = False

class ExamUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    time_limit: Optional[int] = None
    pass_score: Optional[float] = None
    question_count: Optional[int] = None
    show_answer_after: Optional[bool] = None
    show_analysis: Optional[bool] = None
    randomize: Optional[bool] = None
    access_code_enabled: Optional[bool] = None
    is_active: Optional[bool] = None

class ExamOut(BaseModel):
    id: int
    title: str
    bank_id: int
    description: str
    time_limit: int
    pass_score: float
    question_count: int
    show_answer_after: bool
    show_analysis: bool
    randomize: bool
    access_code: str
    access_code_enabled: bool
    is_active: bool
    created_at: datetime
    class Config: from_attributes = True

# ---- Quiz Session ----
class StartQuizRequest(BaseModel):
    participant_name: str = "匿名用户"
    participant_id: str = ""
    access_code: str = ""

class SubmitAnswerRequest(BaseModel):
    session_id: int
    question_id: int
    answer: List[str]

class FinishQuizRequest(BaseModel):
    session_id: int
    time_spent: int = 0

class SessionOut(BaseModel):
    id: int
    exam_id: int
    participant_name: str
    score: float
    total_score: float
    correct_count: int
    wrong_count: int
    is_finished: bool
    started_at: datetime
    finished_at: Optional[datetime]
    time_spent: int
    class Config: from_attributes = True

# ---- AI Generate ----
class AIGenerateRequest(BaseModel):
    bank_id: int
    knowledge_base_id: Optional[int] = None
    custom_text: str = ""
    single_count: int = 5
    multiple_count: int = 3
    judge_count: int = 2
    difficulty: int = 2
    focus_points: str = ""
