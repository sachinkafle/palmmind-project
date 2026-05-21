import os
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from google.oauth2 import service_account
from googleapiclient.discovery import build
from app.config import settings

logger = logging.getLogger(__name__)

class CalendarService:
    def __init__(self):
        self.service = None
        self.creds = None
        
        # Check if service account JSON path or raw JSON exists
        creds_json = settings.GOOGLE_SERVICE_ACCOUNT_JSON
        if creds_json:
            try:
                if os.path.exists(creds_json):
                    self.creds = service_account.Credentials.from_service_account_file(
                        creds_json,
                        scopes=['https://www.googleapis.com/auth/calendar']
                    )
                    self.service = build('calendar', 'v3', credentials=self.creds)
                    logger.info("Connected to Google Calendar API via service account credentials file.")
                elif creds_json.startswith('{'):
                    info = json.loads(creds_json)
                    self.creds = service_account.Credentials.from_service_account_info(
                        info,
                        scopes=['https://www.googleapis.com/auth/calendar']
                    )
                    self.service = build('calendar', 'v3', credentials=self.creds)
                    logger.info("Connected to Google Calendar API via inline service account info.")
            except Exception as e:
                logger.error(f"Failed to initialize Google Calendar API: {e}. Calendar will operate in Mock mode.")
        else:
            logger.warning("GOOGLE_SERVICE_ACCOUNT_JSON is not configured. Running in Calendar Mock mode.")

    async def create_event(
        self, 
        calendar_id: str, 
        title: str, 
        start_time: datetime, 
        duration_minutes: int, 
        attendee_email: str,
        description: str = ""
    ) -> str:
        """
        Creates a new event in Google Calendar.
        Returns the event ID.
        """
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        event_body = {
            'summary': title,
            'description': description,
            'start': {
                'dateTime': start_time.isoformat(),
                'timeZone': 'UTC',
            },
            'end': {
                'dateTime': end_time.isoformat(),
                'timeZone': 'UTC',
            },
            'attendees': [
                {'email': attendee_email},
            ],
            'reminders': {
                'useDefault': True,
            },
        }

        if self.service:
            try:
                # Run sync Google API call in an executor is fine, but we can do simple sync call here
                # or use loop.run_in_executor for complete async purity
                event = self.service.events().insert(
                    calendarId=calendar_id, 
                    body=event_body
                ).execute()
                event_id = event.get('id')
                logger.info(f"Created Google Calendar event: {event_id}")
                return event_id
            except Exception as e:
                logger.error(f"Error creating Google Calendar event: {e}. Falling back to mock ID.")
                
        # Mock Event Creation
        mock_event_id = f"mock-evt-{int(datetime.utcnow().timestamp())}"
        logger.info(f"Created MOCK Calendar event (ID: {mock_event_id}) for {attendee_email} at {start_time}")
        return mock_event_id

    async def reschedule_event(
        self, 
        calendar_id: str, 
        event_id: str, 
        new_start_time: datetime, 
        duration_minutes: int
    ) -> bool:
        """Updates start and end times for an existing event."""
        new_end_time = new_start_time + timedelta(minutes=duration_minutes)
        
        if self.service and not event_id.startswith("mock-"):
            try:
                event = self.service.events().get(calendarId=calendar_id, eventId=event_id).execute()
                event['start'] = {'dateTime': new_start_time.isoformat(), 'timeZone': 'UTC'}
                event['end'] = {'dateTime': new_end_time.isoformat(), 'timeZone': 'UTC'}
                
                self.service.events().update(
                    calendarId=calendar_id, 
                    eventId=event_id, 
                    body=event
                ).execute()
                logger.info(f"Rescheduled Google Calendar event: {event_id}")
                return True
            except Exception as e:
                logger.error(f"Error rescheduling Google Calendar event: {e}")
                return False
                
        logger.info(f"Rescheduled MOCK Calendar event (ID: {event_id}) to new time: {new_start_time}")
        return True

    async def cancel_event(self, calendar_id: str, event_id: str) -> bool:
        """Deletes an event from Google Calendar."""
        if self.service and not event_id.startswith("mock-"):
            try:
                self.service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
                logger.info(f"Cancelled Google Calendar event: {event_id}")
                return True
            except Exception as e:
                logger.error(f"Error deleting Google Calendar event: {e}")
                return False
                
        logger.info(f"Cancelled MOCK Calendar event (ID: {event_id})")
        return True
