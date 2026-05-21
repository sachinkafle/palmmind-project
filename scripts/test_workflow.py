import os
import sys
import asyncio
import logging

# Ensure project root directory is in sys.path for relative imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_core.messages import HumanMessage
from app.dependencies import get_workflow_app, get_mongo_service
from app.config import settings

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s]: %(message)s")
logger = logging.getLogger(__name__)

async def run_e2e_test():
    logger.info("Initializing multi-tenant sales agent LangGraph application for local testing...")
    
    # Force API keys if empty to run under offline fallbacks safely
    if not settings.OPENAI_API_KEY:
        logger.warning("OPENAI_API_KEY is blank. Running with placeholders. Note: Structured extractor node requires valid LLM credentials to parse OpenAI calls properly.")
    
    workflow = get_workflow_app()
    mongo_service = get_mongo_service()
    
    # We will test two different sessions to show multi-tenant boundary separation and memory checkpointer isolation!
    
    # -------------------------------------------------------------
    # TEST SESSION 1: RAG Query for Org1 Branch A
    # -------------------------------------------------------------
    logger.info("\n=== TEST RUN 1: RAG retrieval for Org 1 Branch A ===")
    config1 = {"configurable": {"thread_id": "test_session_1"}}
    
    msg1 = HumanMessage(content="What packages do you offer and do you have custom consulting support?")
    state1 = {
        "messages": [msg1],
        "org_id": "org1",
        "branch_id": "branchA",
        "session_id": "test_session_1"
    }
    
    out1 = await workflow.ainvoke(state1, config=config1)
    print(f"User: {msg1.content}")
    print(f"Intent: {out1.get('intent')}")
    print(f"Agent: {out1.get('response')}\n")
    
    # -------------------------------------------------------------
    # TEST SESSION 2: Lead Capture Flow (Turn-based)
    # -------------------------------------------------------------
    logger.info("=== TEST RUN 2: Turn-based conversational lead capture for Org 1 Branch B ===")
    config2 = {"configurable": {"thread_id": "test_session_2"}}
    
    # Turn A
    msg2a = HumanMessage(content="I want to buy your SaaS enterprise pack immediately!")
    state2a = {
        "messages": [msg2a],
        "org_id": "org1",
        "branch_id": "branchB",
        "session_id": "test_session_2"
    }
    out2a = await workflow.ainvoke(state2a, config=config2)
    print(f"User: {msg2a.content}")
    print(f"Intent: {out2a.get('intent')}")
    print(f"Agent: {out2a.get('response')}")
    print(f"State Details: {out2a.get('lead')}\n")
    
    # Turn B
    msg2b = HumanMessage(content="My name is Sachin and email is sachin@outlook.com. Let's do it.")
    state2b = {
        "messages": [msg2b],
        "org_id": "org1",
        "branch_id": "branchB",
        "session_id": "test_session_2"
    }
    out2b = await workflow.ainvoke(state2b, config=config2)
    print(f"User: {msg2b.content}")
    print(f"Intent: {out2b.get('intent')}")
    print(f"Agent: {out2b.get('response')}")
    print(f"State Details: {out2b.get('lead')}\n")
    
    # -------------------------------------------------------------
    # TEST SESSION 3: Appointment Booking Flow
    # -------------------------------------------------------------
    logger.info("=== TEST RUN 3: Appointment Booking Simulation ===")
    config3 = {"configurable": {"thread_id": "test_session_3"}}
    
    msg3 = HumanMessage(content="Can I schedule a quick call tomorrow at 11am? I am Thomas, contact thomas@gmail.com")
    state3 = {
        "messages": [msg3],
        "org_id": "org1",
        "branch_id": "branchA",
        "session_id": "test_session_3"
    }
    out3 = await workflow.ainvoke(state3, config=config3)
    print(f"User: {msg3.content}")
    print(f"Intent: {out3.get('intent')}")
    print(f"Agent: {out3.get('response')}")
    print(f"Booking Reference: {out3.get('booking_id')}\n")

if __name__ == "__main__":
    # Standard python async execution entry
    try:
        asyncio.run(run_e2e_test())
    except Exception as err:
        logger.error(f"Test run failure: {err}")
