import logging
from typing import Dict, Any, List, Optional
from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings
from app.models.lead import Lead
from app.models.booking import Booking

logger = logging.getLogger(__name__)

class MongoService:
    def __init__(self):
        self.client = None
        self.db = None
        self.mock_db = {
            "leads": {},
            "bookings": {},
            "tenant_config": {
                # Setup a default calendar ID mapping for testing
                "org1__branchA": {"calendar_id": "primary", "email": "admin@org1.com"},
                "org1__branchB": {"calendar_id": "primary", "email": "sales@org1.com"}
            }
        }
        
        if settings.MONGODB_URL:
            try:
                self.client = AsyncIOMotorClient(settings.MONGODB_URL)
                self.db = self.client[settings.MONGODB_DB_NAME]
                logger.info(f"Connected to MongoDB database: {settings.MONGODB_DB_NAME}")
            except Exception as e:
                logger.error(f"Failed to connect to MongoDB: {e}. Falling back to In-Memory DB.")
        else:
            logger.warning("MONGODB_URL is not set. Running in Mock In-Memory DB mode.")

    async def save_lead(self, lead: Lead) -> str:
        """Saves or updates a lead in the database."""
        lead_dict = lead.model_dump(by_alias=True)
        if "_id" in lead_dict and lead_dict["_id"] is None:
            del lead_dict["_id"]
            
        # Create a unique key for lookup/upsert
        session_id = lead.session_id
        
        if self.db is not None:
            try:
                result = await self.db.leads.update_one(
                    {"session_id": session_id, "org_id": lead.org_id, "branch_id": lead.branch_id},
                    {"$set": lead_dict},
                    upsert=True
                )
                logger.info(f"Saved lead to MongoDB for session {session_id}")
                return str(result.upserted_id or session_id)
            except Exception as e:
                logger.error(f"Error saving lead to MongoDB: {e}")
                
        # Mock / Fallback storage
        self.mock_db["leads"][session_id] = lead_dict
        logger.info(f"Saved lead to Mock DB for session {session_id}")
        return session_id

    async def get_lead_by_session(self, org_id: str, branch_id: str, session_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a lead by session, org, and branch."""
        if self.db is not None:
            try:
                return await self.db.leads.find_one({
                    "session_id": session_id,
                    "org_id": org_id,
                    "branch_id": branch_id
                })
            except Exception as e:
                logger.error(f"Error retrieving lead from MongoDB: {e}")
                
        return self.mock_db["leads"].get(session_id)

    async def save_booking(self, booking: Booking) -> str:
        """Saves a booking to the database."""
        booking_dict = booking.model_dump(by_alias=True)
        if "_id" in booking_dict and booking_dict["_id"] is None:
            del booking_dict["_id"]
            
        if self.db is not None:
            try:
                result = await self.db.bookings.update_one(
                    {"details.email": booking.details.email, "org_id": booking.org_id, "branch_id": booking.branch_id, "status": "scheduled"},
                    {"$set": booking_dict},
                    upsert=True
                )
                logger.info(f"Saved booking to MongoDB for {booking.details.email}")
                return str(result.upserted_id or booking.calendar_event_id or "local-booking")
            except Exception as e:
                logger.error(f"Error saving booking to MongoDB: {e}")
                
        self.mock_db["bookings"][booking.calendar_event_id or "local-booking"] = booking_dict
        logger.info(f"Saved booking to Mock DB")
        return booking.calendar_event_id or "local-booking"

    async def get_tenant_config(self, org_id: str, branch_id: str) -> Dict[str, Any]:
        """Gets calendar_id or other settings for this tenant."""
        tenant_key = f"{org_id}__{branch_id}"
        if self.db is not None:
            try:
                config = await self.db.tenant_configs.find_one({"org_id": org_id, "branch_id": branch_id})
                if config:
                    return config
            except Exception as e:
                logger.error(f"Error reading tenant config: {e}")
                
        return self.mock_db["tenant_config"].get(tenant_key, {"calendar_id": "primary"})
