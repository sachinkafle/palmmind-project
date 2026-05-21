import logging
from typing import Dict, Any
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from app.config import settings
from app.agents.state import ConversationState

logger = logging.getLogger(__name__)

class IntentClassification(BaseModel):
    intent: str = Field(
        ...,
        description=(
            "Classify the user intent into exactly one of: "
            "'purchase_interest' (user wants to buy, asks for pricing/plans with intent to purchase), "
            "'information_query' (general info questions, how things work, tech questions), "
            "'book_appointment' (wants to schedule/book a meeting/call), "
            "'reschedule_appointment' (wants to move/reschedule an existing meeting), "
            "'cancel_appointment' (wants to cancel a meeting), "
            "'other' (greetings, simple chat, unrelated questions)."
        )
    )
    reasoning: str = Field(..., description="Brief 1-sentence reasoning for the chosen intent")

class IntentDetectorNode:
    def __init__(self):
        self.llm = ChatOpenAI(
            openai_api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            temperature=0.0
        ).with_structured_output(IntentClassification)
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an AI sales triage specialist. Analyze the last message from the user "
                "in the context of the conversation and determine their immediate intent."
            )),
            ("placeholder", "{messages}")
        ])

    async def __call__(self, state: ConversationState) -> Dict[str, Any]:
        logger.info(f"Running intent_detector node for session: {state.get('session_id')}")
        messages = state.get("messages", [])
        
        if not messages:
            return {"intent": "other"}
            
        try:
            chain = self.prompt | self.llm
            result: IntentClassification = await chain.ainvoke({"messages": messages})
            logger.info(f"Detected intent: '{result.intent}' (Reason: {result.reasoning})")
            return {"intent": result.intent}
        except Exception as e:
            logger.error(f"Failed to detect intent with LLM: {e}. Defaulting to 'other'.")
            return {"intent": "other"}
