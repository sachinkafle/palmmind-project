import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from app.config import settings
from app.agents.state import ConversationState
from app.models.lead import Lead, LeadCaptureData
from app.services.mongo_service import MongoService

logger = logging.getLogger(__name__)

class ExtractedLeadData(BaseModel):
    name: Optional[str] = Field(None, description="User's full name if mentioned")
    email: Optional[str] = Field(None, description="User's email address if mentioned")
    phone: Optional[str] = Field(None, description="User's phone number if mentioned")
    products_interested: Optional[List[str]] = Field(None, description="Products/services user is interested in if mentioned")
    purchase_reason: Optional[str] = Field(None, description="Why the user wants this product/service if mentioned")
    budget: Optional[str] = Field(None, description="User's budget or price limit/expectation if mentioned")

class LeadCaptureNode:
    def __init__(self, mongo_service: MongoService):
        self.mongo_service = mongo_service
        
        # LLM for data extraction
        self.extractor_llm = ChatOpenAI(
            openai_api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            temperature=0.0
        ).with_structured_output(ExtractedLeadData)
        
        # LLM for generating conversational sales rep questions
        self.generator_llm = ChatOpenAI(
            openai_api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            temperature=0.7
        )
        
        self.extraction_prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert sales data analyst. Extract any newly provided contact details, "
                "product interest, reason for interest, or budget from the last user message. "
                "Only output fields that the user explicitly stated or clearly implied. "
                "Leave all other fields as null."
            )),
            ("placeholder", "{messages}")
        ])

    async def __call__(self, state: ConversationState) -> Dict[str, Any]:
        logger.info(f"Running lead_capture node for session: {state.get('session_id')}")
        messages = state.get("messages", [])
        current_lead = state.get("lead", {})
        contact_profile = state.get("contact_profile", {}) or {}
        
        # Ensure lead dict is fully initialized
        for field in ["name", "email", "phone", "products_interested", "purchase_reason", "budget"]:
            if field not in current_lead:
                current_lead[field] = None
                
        # Sync lead details from the single source of truth (contact_profile)
        for field in ["name", "email", "phone"]:
            if contact_profile.get(field):
                current_lead[field] = contact_profile[field]
                
        # 1. Extract details from latest message
        try:
            extraction_chain = self.extraction_prompt | self.extractor_llm
            extracted: ExtractedLeadData = await extraction_chain.ainvoke({"messages": messages})
            
            # Merge extracted data into current lead and contact_profile SSOT
            if extracted.name:
                current_lead["name"] = extracted.name
                contact_profile["name"] = extracted.name
            if extracted.email:
                current_lead["email"] = extracted.email
                contact_profile["email"] = extracted.email
            if extracted.phone:
                current_lead["phone"] = extracted.phone
                contact_profile["phone"] = extracted.phone
                
            if extracted.products_interested: current_lead["products_interested"] = extracted.products_interested
            if extracted.purchase_reason: current_lead["purchase_reason"] = extracted.purchase_reason
            if extracted.budget: current_lead["budget"] = extracted.budget
            
            logger.info(f"Merged lead state: {current_lead} | Contact profile: {contact_profile}")
        except Exception as e:
            logger.error(f"Error during lead data extraction: {e}")

        # 2. Check for missing fields
        missing_fields = []
        if not current_lead.get("products_interested"): missing_fields.append("products of interest")
        if not current_lead.get("purchase_reason"): missing_fields.append("reason for interest")
        if not current_lead.get("budget"): missing_fields.append("budget or price expectations")
        if not current_lead.get("name"): missing_fields.append("name")
        if not current_lead.get("email"): missing_fields.append("email address")
        if not current_lead.get("phone"): missing_fields.append("phone number")

        # 3. If everything is captured, save to MongoDB and finalize
        if not missing_fields:
            logger.info("All lead details captured! Saving to database.")
            lead_obj = Lead(
                org_id=state["org_id"],
                branch_id=state["branch_id"],
                session_id=state["session_id"],
                data=LeadCaptureData(**current_lead),
                is_complete=True
            )
            await self.mongo_service.save_lead(lead_obj)
            
            # Transition message
            response_text = (
                f"Awesome! Thank you so much, {current_lead['name']}. I've successfully captured your request. "
                f"Our team will reach out to you shortly at {current_lead['email']} (or {current_lead['phone']}). "
                f"Now, let me address your queries or help you schedule a dedicated call with our expert team!"
            )
            return {
                "lead": current_lead,
                "contact_profile": contact_profile,
                "lead_complete": True,
                "response": response_text,
                "messages": [AIMessage(content=response_text)]
            }

        # 4. Prompt user for exactly ONE missing field in a conversational sales-rep way
        next_field_to_ask = missing_fields[0]
        logger.info(f"Next field to capture: {next_field_to_ask}")
        
        prompt_generator = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an extremely charming, helpful, and professional sales representative. "
                "Your goal is to converse with the user and gather their lead information. "
                "Currently, we need to gather their: {field_to_ask}.\n\n"
                "Review the conversation history and ask a warm, engaging question to obtain this specific details. "
                "Keep your response natural, single-focused (only ask for ONE detail), and professional. "
                "Do NOT sound like a form or template. Acknowledge what they've already shared."
            )),
            ("placeholder", "{messages}")
        ])
        
        try:
            generator_chain = prompt_generator | self.generator_llm
            ai_msg = await generator_chain.ainvoke({
                "messages": messages,
                "field_to_ask": next_field_to_ask
            })
            
            return {
                "lead": current_lead,
                "contact_profile": contact_profile,
                "lead_complete": False,
                "response": ai_msg.content,
                "messages": [ai_msg]
            }
        except Exception as e:
            logger.error(f"Error generating sales question: {e}")
            fallback_msg = f"That sounds great! Could you please share your {next_field_to_ask} so I can assist you better?"
            return {
                "lead": current_lead,
                "contact_profile": contact_profile,
                "lead_complete": False,
                "response": fallback_msg,
                "messages": [AIMessage(content=fallback_msg)]
            }
