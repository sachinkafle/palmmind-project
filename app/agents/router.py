import logging
from app.agents.state import ConversationState

logger = logging.getLogger(__name__)

def route_intent(state: ConversationState) -> str:
    """
    Conditional edge function that analyzes the current state and directs 
    the execution to the correct downstream node.
    """
    intent = state.get("intent", "other")
    lead = state.get("lead", {})
    lead_complete = state.get("lead_complete", False)
    
    logger.info(f"Routing state. Intent: '{intent}', Lead Complete: {lead_complete}")
    
    # 1. Purchase interest OR ongoing/incomplete lead capture takes absolute precedence!
    # If the user showed purchase interest, we must capture their lead first.
    # If a lead is in progress (some fields are set) but not yet finished, continue lead capture.
    has_partial_lead = any(lead.values()) if lead else False
    
    if (intent == "purchase_interest" or (has_partial_lead and not lead_complete)):
        if not lead_complete:
            logger.info("Routing to -> 'lead_capture'")
            return "lead_capture"
            
    # 2. Routing for appointments
    if intent in ["book_appointment", "reschedule_appointment", "cancel_appointment"]:
        logger.info("Routing to -> 'booking'")
        return "booking"
        
    # 3. Routing for information queries / FAQs (RAG)
    if intent == "information_query":
        logger.info("Routing to -> 'rag_retriever'")
        return "rag_retriever"
        
    # 4. For greetings, simple chats, or general conversation:
    # We can route to 'rag_retriever' to see if there's any matching default context, 
    # or just end and let the general assistant chat. Let's route to 'rag_retriever' as a default
    # since it will search the KB or provide a friendly brand response.
    logger.info("Default routing to -> 'rag_retriever'")
    return "rag_retriever"
