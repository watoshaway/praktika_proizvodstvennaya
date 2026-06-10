from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
import httpx
import re
import json
import logging

from src.infrastructure.database import get_db
from src.core.models.user import User
from src.core.models.article import Article
from src.core.models.ticket import Ticket
from src.api.v1.auth import get_current_user_required

router = APIRouter(prefix="/chatbot", tags=["Чатбот"])
logger = logging.getLogger(__name__)


class MessageRequest(BaseModel):
    message: str


class MessageResponse(BaseModel):
    reply: str
    articles: Optional[List[dict]] = None
    need_ticket: bool = False
    state: str


user_histories = {}


def search_articles(db: Session, query: str) -> List[dict]:
    # Стоп-слова (можно дополнить)
    stop_words = {'не', 'нет', 'ни', 'бы', 'без', 'вдруг', 'вне', 'внутри', 'для', 'до', 'за',
                  'из', 'или', 'к', 'как', 'кроме', 'между', 'на', 'над', 'о', 'об', 'от',
                  'перед', 'по', 'под', 'при', 'про', 'с', 'со', 'у', 'через', 'и', 'но', 'а',
                  'да', 'же', 'ли', 'то', 'вот', 'это', 'этих', 'этой', 'этом', 'эту', 'эти',
                  'этот', 'могу', 'помоги', 'пожалуйста', 'нужно', 'надо', 'хочу', 'сделать',
                  'заставить', 'работать', 'не работает', 'не могу', 'не получается'}
    
    # Разбиваем запрос на слова и фильтруем
    words = [w for w in query.lower().split() if len(w) > 2 and w not in stop_words]
    
    if not words:
        # Если значимых слов нет, ищем по всей фразе
        articles = db.query(Article).filter(
            (Article.title.contains(query)) | (Article.content.contains(query))
        ).limit(3).all()
    else:
        # Строим условия для каждого слова (поиск по заголовку и содержимому)
        from sqlalchemy import or_
        conditions = []
        for w in words:
            conditions.append(Article.title.contains(w))
            conditions.append(Article.content.contains(w))
        articles = db.query(Article).filter(or_(*conditions)).limit(3).all()
    
    return [{"id": a.id, "title": a.title} for a in articles]

def create_ticket(db: Session, user_id: int, title: str, description: str) -> str:
    """Создание заявки"""
    last_ticket = db.query(Ticket).order_by(Ticket.id.desc()).first()
    last_num = int(last_ticket.ticket_number[3:]) if last_ticket else 0
    ticket_number = f"REQ{last_num + 1:06d}"
    
    ticket = Ticket(
        ticket_number=ticket_number,
        requester_id=user_id,
        title=title[:255],
        description=description[:5000],
        status="registered",
        assignee_id=None
    )
    db.add(ticket)
    db.commit()
    
    return ticket_number


def process_model_response(response_text: str, db: Session, user_id: int, original_message: str) -> str:
    """Обрабатывает ответ модели, извлекая команды"""
    
    # Проверка на команду поиска статей
    search_match = re.search(r'\[SEARCH:(.*?)\]', response_text, re.IGNORECASE)
    if search_match:
        query = search_match.group(1).strip()
        articles = search_articles(db, query)
        if articles:
            # Формируем список статей со ССЫЛКАМИ
            article_list = []
            for a in articles:
                article_list.append(f"- [{a['title']}](/knowledge-base/{a['id']})")
            return f"📚 **Нашёл статьи:**\n" + "\n".join(article_list) + "\n\nПомогло? (да/нет)"
        else:
            return "😕 Не могу найти решение в базе знаний.\n\nСоздать заявку в поддержку? (да/нет)"
    
    # Остальной код без изменений...
    create_match = re.search(r'\[CREATE:(.*?)\]', response_text, re.IGNORECASE)
    if create_match:
        try:
            parts = create_match.group(1).split("|")
            title = parts[0].strip()
            description = parts[1].strip() if len(parts) > 1 else original_message
            ticket_number = create_ticket(db, user_id, title, description)
            return f"✅ Заявка #{ticket_number} создана! Следить за статусом можно на главной странице.\n\n🔌 Ассистент покинул чат"
        except Exception as e:
            logger.error(f"Ошибка создания заявки: {e}")
            return "❌ Ошибка при создании заявки. Попробуйте ещё раз."
    
    return response_text


@router.post("/message", response_model=MessageResponse)
async def chat_message(
    request: Request,
    data: MessageRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_required)
):
    user_id = current_user.id
    
    if user_id not in user_histories:
        user_histories[user_id] = []
    
    messages = user_histories[user_id]
    messages.append({"role": "user", "content": data.message})
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            "http://localhost:11434/api/chat",
            json={
                "model": "techsupport",
                "messages": messages,
                "stream": False
            }
        )
        
        if response.status_code != 200:
            raise HTTPException(status_code=500, detail="Ошибка при обращении к модели")
        
        result = response.json()
        raw_reply = result["message"]["content"]
        
        # Обрабатываем ответ модели
        reply = process_model_response(raw_reply, db, user_id, data.message)
        
        messages.append({"role": "assistant", "content": reply})
        
        if len(messages) > 20:
            user_histories[user_id] = messages[-20:]
        
        return MessageResponse(
            reply=reply,
            articles=None,
            need_ticket=False,
            state="ACTIVE"
        )


@router.post("/reset")
async def reset_chat(current_user: User = Depends(get_current_user_required)):
    user_id = current_user.id
    if user_id in user_histories:
        del user_histories[user_id]
    return {"success": True}