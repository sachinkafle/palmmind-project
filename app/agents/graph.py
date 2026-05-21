import logging
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from app.agents.state import ConversationState
from app.agents.nodes.intent_detector import IntentDetectorNode
from app.agents.nodes.lead_capture import LeadCaptureNode
from app.agents.nodes.rag_retriever import RAGRetrieverNode
from app.agents.nodes.booking import BookingNode
from app.agents.router import route_intent

from app.services.pinecone_service import PineconeService
from app.services.mongo_service import MongoService
from app.services.calendar_service import CalendarService
from app.services.email_service import EmailService

logger = logging.getLogger(__name__)

def compile_workflow(
    pinecone_service: PineconeService,
    mongo_service: MongoService,
    calendar_service: CalendarService,
    email_service: EmailService
):
    """
    Compiles the dynamic LangGraph conversation flow with a state memory saver.
    """
    logger.info("Initializing LangGraph workflow...")
    
    # 1. Instantiate Nodes
    intent_detector = IntentDetectorNode()
    lead_capture = LeadCaptureNode(mongo_service=mongo_service)
    rag_retriever = RAGRetrieverNode(pinecone_service=pinecone_service)
    booking = BookingNode(
        calendar_service=calendar_service,
        email_service=email_service,
        mongo_service=mongo_service
    )
    
    # 2. Build StateGraph
    workflow = StateGraph(ConversationState)
    
    # Add nodes to graph
    workflow.add_node("intent_detector", intent_detector)
    workflow.add_node("lead_capture", lead_capture)
    workflow.add_node("rag_retriever", rag_retriever)
    workflow.add_node("booking", booking)
    
    # Set the starting node
    workflow.set_entry_point("intent_detector")
    
    # 3. Define routing edges
    workflow.add_conditional_edges(
        "intent_detector",
        route_intent,
        {
            "lead_capture": "lead_capture",
            "booking": "booking",
            "rag_retriever": "rag_retriever"
        }
    )
    
    # End workflows
    workflow.add_edge("lead_capture", END)
    workflow.add_edge("rag_retriever", END)
    workflow.add_edge("booking", END)
    
    # 4. Compile with checkpointer for in-memory session persistence
    memory = MemorySaver()
    compiled_app = workflow.compile(checkpointer=memory)
    logger.info("LangGraph workflow successfully compiled.")
    return compiled_app
