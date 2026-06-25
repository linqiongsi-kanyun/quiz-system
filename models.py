from sqlalchemy import Column, Integer, String, Text, Boolean, Float, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base

class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    hashed_password = Column(String(200), nullable=False)
    created_at = Column(DateTime, server_default=func.now())

class KnowledgeBase(Base):
    __tablename__ = "knowledge_bases"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    file_path = Column(String(500), default="")
    file_name = Column(String(200), default="")
    content = Column(Text, default="")          # 提取的文本内容
    created_at = Column(DateTime, server_default=func.now())
    question_banks = relationship("QuestionBank", back_populates="knowledge_base")

class QuestionBank(Base):
    __tablename__ = "question_banks"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    knowledge_base_id = Column(Integer, ForeignKey("knowledge_bases.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    knowledge_base = relationship("KnowledgeBase", back_populates="question_banks")
    questions = relationship("Question", back_populates="bank", cascade="all, delete-orphan")
    exams = relationship("Exam", back_populates="bank")

class Question(Base):
    __tablename__ = "questions"
    id = Column(Integer, primary_key=True)
    bank_id = Column(Integer, ForeignKey("question_banks.id"), nullable=False)
    type = Column(String(20), nullable=False)   # single / multiple / judge
    content = Column(Text, nullable=False)       # 题目内容
    options = Column(JSON, default=list)         # 选项列表 [{"key":"A","text":"..."},...]
    answer = Column(JSON, nullable=False)        # 正确答案 ["A"] 或 ["A","B"] 或 ["True"]
    explanation = Column(Text, default="")       # 解析
    knowledge_point = Column(String(500), default="")  # 考点出处
    difficulty = Column(Integer, default=2)      # 1-5 难度
    created_at = Column(DateTime, server_default=func.now())
    bank = relationship("QuestionBank", back_populates="questions")

class Exam(Base):
    __tablename__ = "exams"
    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    bank_id = Column(Integer, ForeignKey("question_banks.id"), nullable=False)
    description = Column(Text, default="")
    time_limit = Column(Integer, default=0)      # 分钟，0=不限时
    pass_score = Column(Float, default=60.0)     # 及格分数线
    question_count = Column(Integer, default=0)  # 抽题数量，0=全部
    show_answer_after = Column(Boolean, default=True)   # 每题答完显示答案
    show_analysis = Column(Boolean, default=True)       # 显示解析
    randomize = Column(Boolean, default=False)          # 随机排序
    access_code = Column(String(20), default="")        # 外网验证码
    access_code_enabled = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    bank = relationship("QuestionBank", back_populates="exams")
    sessions = relationship("ExamSession", back_populates="exam")

class ExamSession(Base):
    __tablename__ = "exam_sessions"
    id = Column(Integer, primary_key=True)
    exam_id = Column(Integer, ForeignKey("exams.id"), nullable=False)
    participant_name = Column(String(100), default="匿名用户")
    participant_id = Column(String(100), default="")    # 工号/学号
    started_at = Column(DateTime, server_default=func.now())
    finished_at = Column(DateTime, nullable=True)
    is_finished = Column(Boolean, default=False)
    score = Column(Float, default=0.0)
    total_score = Column(Float, default=100.0)
    correct_count = Column(Integer, default=0)
    wrong_count = Column(Integer, default=0)
    question_order = Column(JSON, default=list)   # 题目ID顺序
    answers = Column(JSON, default=dict)           # {question_id: [答案列表]}
    time_spent = Column(Integer, default=0)        # 答题耗时（秒）
    ip_address = Column(String(50), default="")
    exam = relationship("Exam", back_populates="sessions")
