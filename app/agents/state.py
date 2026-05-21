from typing import Dict, Any, List, Optional, TypedDict, Annotated
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class ConversationState(TypedDict):
    # Standard conversation messages log (threaded via add_messages reducer)
    messages: Annotated[List[BaseMessage], add_messages]
    
    # Multi-tenant scoping parameters
    org_id: str
    branch_id: str
    session_id: str
    
    # Single Source of Truth for Contact Profiles
    contact_profile: Dict[str, Any]
    
    # Detected user intent
    intent: Optional[str]
    
    # Lead collection state
    lead: Dict[str, Any]
    lead_complete: bool
    
    # Appointment collection state
    booking: Dict[str, Any]
    booking_id: Optional[str]
    
    # Retrieval-Augmented Generation context
    rag_context: List[str]
    
    # Ultimate assistant response string for this turn
    response: str
