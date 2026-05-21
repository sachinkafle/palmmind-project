import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.api.chat import router as chat_router

# Configure high-quality logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Initialize FastAPI App
app = FastAPI(
    title=settings.APP_NAME,
    description="A multi-tenant conversational sales agent orchestrator with RAG, Lead Capture, and Calendar integrations.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configure CORS for decoupled web clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Routers
app.include_router(chat_router)

@app.get("/health", tags=["Status"])
async def health_check():
    """Service status checking endpoint."""
    return {
        "status": "healthy",
        "app_name": settings.APP_NAME,
        "openai_configured": bool(settings.OPENAI_API_KEY),
        "pinecone_configured": bool(settings.PINECONE_API_KEY),
        "mongodb_configured": bool(settings.MONGODB_URL),
        "calendar_configured": bool(settings.GOOGLE_SERVICE_ACCOUNT_JSON)
    }

if __name__ == "__main__":
    import uvicorn
    logger.info("Starting uvicorn server locally...")
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
