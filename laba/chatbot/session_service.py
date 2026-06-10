from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional, Dict, Any

from src.core.models.chat_session import ChatSession
from src.core.models.user import User

class ChatSessionService:
    """Сервис для управления сессиями чатбота"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def get_or_create_session(self, user_id: int) -> ChatSession:
        """Получить активную сессию пользователя или создать новую"""
        session = self.db.query(ChatSession).filter(
            ChatSession.user_id == user_id
        ).order_by(ChatSession.last_activity.desc()).first()
        
        if not session:
            session = ChatSession(
                user_id=user_id,
                state="START",
                context={}
            )
            self.db.add(session)
            self.db.commit()
            self.db.refresh(session)
        
        return session
    
    def update_state(self, session_id: int, state: str) -> ChatSession:
        """Обновить состояние диалога"""
        session = self.db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if session:
            session.state = state
            session.last_activity = datetime.now()
            self.db.commit()
            self.db.refresh(session)
        return session
    
    def update_context(self, session_id: int, context: Dict[str, Any]) -> ChatSession:
        """Обновить контекст диалога"""
        session = self.db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if session:
            # Объединяем контексты
            if session.context is None:
                session.context = {}
            session.context.update(context)
            session.last_activity = datetime.now()
            self.db.commit()
            self.db.refresh(session)
        return session
    
    def get_context_value(self, session_id: int, key: str, default=None):
        """Получить значение из контекста по ключу"""
        session = self.db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if session and session.context:
            return session.context.get(key, default)
        return default
    
    def reset_session(self, user_id: int) -> ChatSession:
        """Сбросить сессию пользователя (создать новую)"""
        # Удаляем старые сессии (опционально)
        old_sessions = self.db.query(ChatSession).filter(ChatSession.user_id == user_id).all()
        for s in old_sessions:
            self.db.delete(s)
        self.db.commit()
        
        # Создаём новую
        new_session = ChatSession(
            user_id=user_id,
            state="START",
            context={}
        )
        self.db.add(new_session)
        self.db.commit()
        self.db.refresh(new_session)
        return new_session
    
    def delete_old_sessions(self, days: int = 7):
        """Удалить старые неактивные сессии (для очистки)"""
        from datetime import timedelta
        cutoff = datetime.now() - timedelta(days=days)
        old_sessions = self.db.query(ChatSession).filter(
            ChatSession.last_activity < cutoff
        ).all()
        for s in old_sessions:
            self.db.delete(s)
        self.db.commit()
        return len(old_sessions)
    
    def get_user_sessions_stats(self, user_id: int) -> dict:
        """Получить статистику сессий пользователя"""
        sessions = self.db.query(ChatSession).filter(ChatSession.user_id == user_id).all()
        return {
            "total_sessions": len(sessions),
            "active_sessions": len([s for s in sessions if s.state != "END"]),
            "completed_sessions": len([s for s in sessions if s.state == "END"]),
            "last_activity": max([s.last_activity for s in sessions]) if sessions else None
        }
