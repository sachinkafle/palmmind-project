import logging
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from langchain_core.messages import HumanMessage

from app.models.chat import ChatRequest, ChatResponse
from app.models.lead import Lead
from app.models.booking import Booking
from app.dependencies import get_workflow_app, get_mongo_service
from app.services.mongo_service import MongoService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Chat & Sales"])

GREETINGS = {"hi", "hello", "hey", "greetings", "yo", "good morning", "good afternoon", "good evening"}
FAREWELLS_THANKS = {"thank you", "thanks", "thanks!", "thank you!", "bye", "goodbye", "awesome thanks", "appreciate it"}

def get_fast_bypass_response(message: str) -> Optional[str]:
    """Inspects the input string and returns a static high-quality brand response instantly if it is low-complexity."""
    clean_msg = message.strip().strip(".,!?").lower()
    
    if clean_msg in GREETINGS:
        return (
            "Hello! Welcome to our sales desk. How can I help you today? "
            "Feel free to ask about our packages or let me know if you would like to schedule a call!"
        )
        
    if clean_msg in FAREWELLS_THANKS:
        return (
            "You are very welcome! Please let me know if there is anything else I can help you with. "
            "Have a fantastic day ahead!"
        )
        
    return None

@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(
    request: ChatRequest,
    workflow = Depends(get_workflow_app)
):
    """
    Core conversational endpoint. Directs multi-tenant queries, detects intent,
    captures leads, and schedules appointments.
    """
    logger.info(f"Received chat request on session: {request.session_id} for tenant: {request.org_id}/{request.branch_id}")
    
    # Execute the Instant Fast-Path Bypass for greetings/thanks to save latency and token costs!
    bypass_reply = get_fast_bypass_response(request.message)
    if bypass_reply:
        logger.info("Bypassed LLM successfully for low-complexity turn (Instant Return).")
        return ChatResponse(
            reply=bypass_reply,
            intent="other",
            lead_complete=False,
            booking_id=None,
            session_state={
                "lead": {},
                "booking": {},
                "rag_context": [],
                "contact_profile": {}
            }
        )
    
    # Configure graph thread for conversation memory persistence
    config = {"configurable": {"thread_id": request.session_id}}
    
    # 1. Prepare input state
    input_message = HumanMessage(content=request.message)
    
    initial_state = {
        "messages": [input_message],
        "org_id": request.org_id,
        "branch_id": request.branch_id,
        "session_id": request.session_id,
        "contact_profile": {}
    }
    
    try:
        # 2. Invoke the compiled LangGraph workflow
        output_state = await workflow.ainvoke(initial_state, config=config)
        
        # 3. Compile response
        reply = output_state.get("response", "I'm here to help, but I had trouble processing that request.")
        intent = output_state.get("intent", "other")
        lead_complete = output_state.get("lead_complete", False)
        booking_id = output_state.get("booking_id")
        
        # Filter metadata or partial records for response wrapper safely
        safe_state = {
            "lead": output_state.get("lead", {}),
            "booking": output_state.get("booking", {}),
            "rag_context": output_state.get("rag_context", []),
            "contact_profile": output_state.get("contact_profile", {})
        }
        
        return ChatResponse(
            reply=reply,
            intent=intent,
            lead_complete=lead_complete,
            booking_id=booking_id,
            session_state=safe_state
        )
        
    except Exception as e:
        logger.error(f"Error executing chat workflow: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred during workflow execution: {str(e)}"
        )

@router.get("/leads", response_model=List[Dict[str, Any]])
async def get_captured_leads(
    org_id: str,
    branch_id: str,
    mongo_service: MongoService = Depends(get_mongo_service)
):
    """Admin route to list all leads captured for a specific org and branch."""
    if mongo_service.db is not None:
        try:
            cursor = mongo_service.db.leads.find({"org_id": org_id, "branch_id": branch_id})
            leads = await cursor.to_list(length=100)
            # Convert ObjectId to string for JSON serialization
            for lead in leads:
                if "_id" in lead:
                    lead["_id"] = str(lead["_id"])
            return leads
        except Exception as e:
            logger.error(f"Error fetching leads: {e}")
            raise HTTPException(status_code=500, detail="Database retrieval failed")
            
    # Mock data return
    leads = [
        val for val in mongo_service.mock_db["leads"].values()
        if val.get("org_id") == org_id and val.get("branch_id") == branch_id
    ]
    return leads

@router.get("/bookings", response_model=List[Dict[str, Any]])
async def get_tenant_bookings(
    org_id: str,
    branch_id: str,
    mongo_service: MongoService = Depends(get_mongo_service)
):
    """Admin route to list all scheduled appointments for an org/branch."""
    if mongo_service.db is not None:
        try:
            cursor = mongo_service.db.bookings.find({"org_id": org_id, "branch_id": branch_id})
            bookings = await cursor.to_list(length=100)
            for booking in bookings:
                if "_id" in booking:
                    booking["_id"] = str(booking["_id"])
            return bookings
        except Exception as e:
            logger.error(f"Error fetching bookings: {e}")
            raise HTTPException(status_code=500, detail="Database retrieval failed")
            
    bookings = [
        val for val in mongo_service.mock_db["bookings"].values()
        if val.get("org_id") == org_id and val.get("branch_id") == branch_id
    ]
    return bookings
