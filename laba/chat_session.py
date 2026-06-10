from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.sql import func
from src.infrastructure.database import Base

class ChatSession(Base):
    __tablename__ = "chat_sessions"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    state = Column(String(50), nullable=False, default="START")
    
    # Данные текущего диалога (в JSON)
    context = Column(JSON, nullable=True, default=dict)
    # Пример context:
    # {
    #   "problem_description": "описание проблемы",
    #   "generated_title": "сгенерированный заголовок",
    #   "found_articles": [1, 2, 3],
    #   "ticket_description": "финальное описание для заявки"
    # }
    
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    last_activity = Column(DateTime, server_default=func.now(), onupdate=func.now())
    
    def __repr__(self):
        return f"<ChatSession(id={self.id}, user_id={self.user_id}, state={self.state})>"
