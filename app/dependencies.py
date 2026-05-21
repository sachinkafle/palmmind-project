import logging
from typing import Generator
from app.services.pinecone_service import PineconeService
from app.services.mongo_service import MongoService
from app.services.calendar_service import CalendarService
from app.services.email_service import EmailService
from app.agents.graph import compile_workflow

logger = logging.getLogger(__name__)

# Singletons for services
_pinecone_service = None
_mongo_service = None
_calendar_service = None
_email_service = None
_workflow_app = None

def get_pinecone_service() -> PineconeService:
    global _pinecone_service
    if _pinecone_service is None:
        _pinecone_service = PineconeService()
    return _pinecone_service

def get_mongo_service() -> MongoService:
    global _mongo_service
    if _mongo_service is None:
        _mongo_service = MongoService()
    return _mongo_service

def get_calendar_service() -> CalendarService:
    global _calendar_service
    if _calendar_service is None:
        _calendar_service = CalendarService()
    return _calendar_service

def get_email_service() -> EmailService:
    global _email_service
    if _email_service is None:
        _email_service = EmailService()
    return _email_service

def get_workflow_app():
    global _workflow_app
    if _workflow_app is None:
        _workflow_app = compile_workflow(
            pinecone_service=get_pinecone_service(),
            mongo_service=get_mongo_service(),
            calendar_service=get_calendar_service(),
            email_service=get_email_service()
        )
    return _workflow_app
