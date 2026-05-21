import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from app.config import settings
from app.agents.state import ConversationState
from app.services.calendar_service import CalendarService
from app.services.email_service import EmailService
from app.services.mongo_service import MongoService
from app.models.booking import Booking, BookingDetails

logger = logging.getLogger(__name__)

class ExtractedBookingParams(BaseModel):
    name: Optional[str] = Field(None, description="Full name of the client booking")
    email: Optional[str] = Field(None, description="Email address of the client")
    phone: Optional[str] = Field(None, description="Phone number of the client")
    start_time: Optional[str] = Field(
        None, 
        description="Desired date and time for the meeting (ISO 8601 string in UTC, e.g. '2026-05-21T15:00:00Z')"
    )
    duration_minutes: Optional[int] = Field(30, description="Meeting duration in minutes")
    description: Optional[str] = Field(None, description="Meeting context or notes")
    event_id: Optional[str] = Field(
        None, 
        description="Google Calendar event ID if the user mentions modifying/cancelling an existing event"
    )

class BookingNode:
    def __init__(
        self, 
        calendar_service: CalendarService, 
        email_service: EmailService,
        mongo_service: MongoService
    ):
        self.calendar_service = calendar_service
        self.email_service = email_service
        self.mongo_service = mongo_service
        
        # LLM for details parsing
        self.extractor_llm = ChatOpenAI(
            openai_api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            temperature=0.0
        ).with_structured_output(ExtractedBookingParams)
        
        # LLM for conversational question generation
        self.generator_llm = ChatOpenAI(
            openai_api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            temperature=0.5
        )

        self.extraction_prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert scheduling assistant. Extract booking variables from the conversation.\n"
                "Current UTC Time: {current_time}\n"
                "If the user says 'tomorrow at 3pm', parse that relative to the current UTC time.\n"
                "Only fill fields that are explicitly provided or can be accurately computed."
            )),
            ("placeholder", "{messages}")
        ])

    async def __call__(self, state: ConversationState) -> Dict[str, Any]:
        logger.info(f"Running booking node for session: {state.get('session_id')}")
        intent = state.get("intent", "book_appointment")
        messages = state.get("messages", [])
        current_booking = state.get("booking", {})
        contact_profile = state.get("contact_profile", {}) or {}
        
        # Ensure dict is initialized
        for field in ["name", "email", "phone", "start_time", "duration_minutes", "description", "event_id"]:
            if field not in current_booking:
                current_booking[field] = None
        if not current_booking.get("duration_minutes"):
            current_booking["duration_minutes"] = 30

        # 1. Extract params using LLM
        current_utc_str = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            chain = self.extraction_prompt | self.extractor_llm
            extracted: ExtractedBookingParams = await chain.ainvoke({
                "messages": messages,
                "current_time": current_utc_str
            })
            
            # Sync contact info from single source of truth (contact_profile)
            for field in ["name", "email", "phone"]:
                if contact_profile.get(field):
                    current_booking[field] = contact_profile[field]
                    
            # Merge fields (if newly extracted by LLM)
            if extracted.name:
                current_booking["name"] = extracted.name
                contact_profile["name"] = extracted.name
            if extracted.email:
                current_booking["email"] = extracted.email
                contact_profile["email"] = extracted.email
            if extracted.phone:
                current_booking["phone"] = extracted.phone
                contact_profile["phone"] = extracted.phone
                
            if extracted.start_time: current_booking["start_time"] = extracted.start_time
            if extracted.duration_minutes: current_booking["duration_minutes"] = extracted.duration_minutes
            if extracted.description: current_booking["description"] = extracted.description
            if extracted.event_id: current_booking["event_id"] = extracted.event_id
            
            # Try to populate name/email/phone from lead capture if still missing, and sync to contact_profile
            lead = state.get("lead", {})
            if lead:
                for field in ["name", "email", "phone"]:
                    if not current_booking.get(field) and lead.get(field):
                        current_booking[field] = lead[field]
                        contact_profile[field] = lead[field]
                    
            logger.info(f"Merged booking state: {current_booking} | Contact profile: {contact_profile}")
        except Exception as e:
            logger.error(f"Error during booking extraction: {e}")

        # Fetch tenant calendar configuration
        tenant_config = await self.mongo_service.get_tenant_config(state["org_id"], state["branch_id"])
        calendar_id = tenant_config.get("calendar_id", "primary")

        # 2. Process based on intent
        if intent == "cancel_appointment":
            res = await self._handle_cancellation(state, current_booking, calendar_id)
        elif intent == "reschedule_appointment":
            res = await self._handle_rescheduling(state, current_booking, calendar_id)
        else: # book_appointment
            res = await self._handle_booking(state, current_booking, calendar_id)
            
        # Return updated contact_profile as well to commit it to the graph state!
        res["contact_profile"] = contact_profile
        return res

    async def _handle_booking(self, state: ConversationState, current_booking: Dict[str, Any], calendar_id: str) -> Dict[str, Any]:
        # Validate critical fields
        missing = []
        if not current_booking.get("name"): missing.append("your full name")
        if not current_booking.get("email"): missing.append("your email address")
        if not current_booking.get("start_time"): missing.append("desired appointment date and time")
        
        if missing:
            ask_prompt = f"Please share {', '.join(missing)} so we can finalize your calendar reservation."
            ai_msg = AIMessage(content=ask_prompt)
            return {
                "booking": current_booking,
                "response": ask_prompt,
                "messages": [ai_msg]
            }
            
        # Parse datetime
        try:
            start_dt = datetime.fromisoformat(current_booking["start_time"].replace("Z", "+00:00"))
        except Exception as e:
            logger.error(f"Failed to parse datetime '{current_booking['start_time']}': {e}")
            ask_prompt = "The format of the date/time wasn't fully clear. Could you please state it clearly (e.g., 'May 25th at 2:00 PM')?"
            return {
                "booking": current_booking,
                "response": ask_prompt,
                "messages": [AIMessage(content=ask_prompt)]
            }
            
        # Call Google Calendar Service
        event_id = await self.calendar_service.create_event(
            calendar_id=calendar_id,
            title=f"Sales Meeting - {current_booking['name']}",
            start_time=start_dt,
            duration_minutes=current_booking["duration_minutes"],
            attendee_email=current_booking["email"],
            description=current_booking.get("description") or "Sales discovery discussion."
        )
        
        # Save to DB
        booking_obj = Booking(
            org_id=state["org_id"],
            branch_id=state["branch_id"],
            session_id=state["session_id"],
            calendar_event_id=event_id,
            details=BookingDetails(**current_booking)
        )
        await self.mongo_service.save_booking(booking_obj)
        
        # Propagate the updated contact info back to the Lead document in MongoDB if it exists (SSOT Sync)
        try:
            lead_in_db = await self.mongo_service.get_lead_by_session(
                state["org_id"], state["branch_id"], state["session_id"]
            )
            if lead_in_db:
                lead_in_db["data"]["name"] = current_booking["name"]
                lead_in_db["data"]["email"] = current_booking["email"]
                lead_in_db["data"]["phone"] = current_booking["phone"]
                
                from app.models.lead import Lead as LeadModel
                updated_lead_obj = LeadModel(**lead_in_db)
                await self.mongo_service.save_lead(updated_lead_obj)
                logger.info(f"Successfully synchronized lead contact details in MongoDB with booking updates.")
        except Exception as sync_err:
            logger.error(f"Failed to propagate contact updates to Lead in MongoDB: {sync_err}")
        
        # Send confirmation email
        time_str = start_dt.strftime("%A, %B %d, %Y at %I:%M %p UTC")
        await self.email_service.send_booking_email(
            to_email=current_booking["email"],
            name=current_booking["name"],
            action="scheduled",
            time_str=time_str,
            details=current_booking.get("description") or "30-min discovery call."
        )
        
        reply = (
            f"Wonderful! I have booked your sales consultation for **{time_str}**.\n"
            f"A confirmation email has been dispatched to **{current_booking['email']}**. "
            f"We look forward to speaking with you!"
        )
        return {
            "booking": current_booking,
            "booking_id": event_id,
            "response": reply,
            "messages": [AIMessage(content=reply)]
        }

    async def _handle_rescheduling(self, state: ConversationState, current_booking: Dict[str, Any], calendar_id: str) -> Dict[str, Any]:
        # Validate fields
        missing = []
        if not current_booking.get("event_id"): missing.append("original event reference/ID")
        if not current_booking.get("start_time"): missing.append("new appointment date and time")
        
        if missing:
            ask_prompt = f"To reschedule, could you please provide {', '.join(missing)}?"
            return {
                "booking": current_booking,
                "response": ask_prompt,
                "messages": [AIMessage(content=ask_prompt)]
            }
            
        try:
            new_start_dt = datetime.fromisoformat(current_booking["start_time"].replace("Z", "+00:00"))
        except Exception as e:
            logger.error(f"Failed to parse datetime: {e}")
            ask_prompt = "Could you please specify the new rescheduled date/time clearly (e.g. 'tomorrow at 4pm')?"
            return {
                "booking": current_booking,
                "response": ask_prompt,
                "messages": [AIMessage(content=ask_prompt)]
            }
            
        # Call Google Calendar Service
        success = await self.calendar_service.reschedule_event(
            calendar_id=calendar_id,
            event_id=current_booking["event_id"],
            new_start_time=new_start_dt,
            duration_minutes=current_booking["duration_minutes"]
        )
        
        if not success:
            fail_reply = "I couldn't locate that specific meeting ID on the calendar to reschedule. Could you please verify the ID?"
            return {
                "booking": current_booking,
                "response": fail_reply,
                "messages": [AIMessage(content=fail_reply)]
            }
            
        # Update MongoDB booking
        booking_obj = Booking(
            org_id=state["org_id"],
            branch_id=state["branch_id"],
            session_id=state["session_id"],
            calendar_event_id=current_booking["event_id"],
            details=BookingDetails(**current_booking),
            status="rescheduled",
            updated_at=datetime.utcnow()
        )
        await self.mongo_service.save_booking(booking_obj)
        
        # Propagate the updated contact info back to the Lead document in MongoDB if it exists (SSOT Sync)
        try:
            lead_in_db = await self.mongo_service.get_lead_by_session(
                state["org_id"], state["branch_id"], state["session_id"]
            )
            if lead_in_db:
                lead_in_db["data"]["name"] = current_booking["name"]
                lead_in_db["data"]["email"] = current_booking["email"]
                lead_in_db["data"]["phone"] = current_booking["phone"]
                
                from app.models.lead import Lead as LeadModel
                updated_lead_obj = LeadModel(**lead_in_db)
                await self.mongo_service.save_lead(updated_lead_obj)
                logger.info(f"Successfully synchronized lead contact details in MongoDB with rescheduled booking updates.")
        except Exception as sync_err:
            logger.error(f"Failed to propagate contact updates to Lead in MongoDB during rescheduling: {sync_err}")
        
        # Email
        time_str = new_start_dt.strftime("%A, %B %d, %Y at %I:%M %p UTC")
        await self.email_service.send_booking_email(
            to_email=current_booking["email"] or "client@email.com",
            name=current_booking["name"] or "Valued Client",
            action="rescheduled",
            time_str=time_str
        )
        
        reply = f"Excellent! I have successfully rescheduled your appointment to **{time_str}** and sent a confirmation email."
        return {
            "booking": current_booking,
            "booking_id": current_booking["event_id"],
            "response": reply,
            "messages": [AIMessage(content=reply)]
        }

    async def _handle_cancellation(self, state: ConversationState, current_booking: Dict[str, Any], calendar_id: str) -> Dict[str, Any]:
        if not current_booking.get("event_id"):
            ask_prompt = "Could you please provide the reference or event ID for the appointment you'd like to cancel?"
            return {
                "booking": current_booking,
                "response": ask_prompt,
                "messages": [AIMessage(content=ask_prompt)]
            }
            
        # Call Google Calendar Service
        success = await self.calendar_service.cancel_event(
            calendar_id=calendar_id,
            event_id=current_booking["event_id"]
        )
        
        if not success:
            fail_reply = "I couldn't locate or delete that event ID on our calendar. Could you verify the appointment reference ID?"
            return {
                "booking": current_booking,
                "response": fail_reply,
                "messages": [AIMessage(content=fail_reply)]
            }
            
        # Update MongoDB booking
        booking_obj = Booking(
            org_id=state["org_id"],
            branch_id=state["branch_id"],
            session_id=state["session_id"],
            calendar_event_id=current_booking["event_id"],
            details=BookingDetails(
                name=current_booking.get("name") or "Cancelled Guest",
                email=current_booking.get("email") or "cancelled@email.com",
                start_time=datetime.utcnow(),
                description="Cancelled appointment"
            ),
            status="cancelled",
            updated_at=datetime.utcnow()
        )
        await self.mongo_service.save_booking(booking_obj)
        
        # Email
        await self.email_service.send_booking_email(
            to_email=current_booking.get("email") or "cancelled@email.com",
            name=current_booking.get("name") or "Valued Guest",
            action="cancelled",
            time_str=datetime.utcnow().strftime("%Y-%m-%d")
        )
        
        reply = "Confirmed! Your appointment has been cancelled, and a notification email has been sent."
        return {
            "booking": current_booking,
            "booking_id": current_booking["event_id"],
            "response": reply,
            "messages": [AIMessage(content=reply)]
        }
