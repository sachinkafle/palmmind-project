import smtplib
import logging
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.config import settings

logger = logging.getLogger(__name__)

class EmailService:
    def __init__(self):
        self.enabled = all([
            settings.SMTP_HOST,
            settings.SMTP_USER,
            settings.SMTP_PASSWORD,
            settings.FROM_EMAIL
        ])
        if self.enabled:
            logger.info(f"Email service initialized using SMTP host: {settings.SMTP_HOST}")
        else:
            logger.warning("SMTP configurations are not complete. Emails will run in Mock/Logged mode.")

    async def send_booking_email(
        self, 
        to_email: str, 
        name: str, 
        action: str, 
        time_str: str, 
        details: str = ""
    ) -> bool:
        """
        Sends booking confirmation, update, or cancellation emails.
        action: 'scheduled' | 'rescheduled' | 'cancelled'
        """
        subject_map = {
            "scheduled": f"Appointment Confirmed - {settings.APP_NAME}",
            "rescheduled": f"Appointment Rescheduled - {settings.APP_NAME}",
            "cancelled": f"Appointment Cancelled - {settings.APP_NAME}"
        }
        
        subject = subject_map.get(action, "Appointment Update")
        
        body_intro = {
            "scheduled": f"Hi {name},<br><br>Your appointment has been successfully scheduled!",
            "rescheduled": f"Hi {name},<br><br>Your appointment has been updated to a new time.",
            "cancelled": f"Hi {name},<br><br>Your appointment has been cancelled as requested."
        }
        
        intro = body_intro.get(action, f"Hi {name},<br><br>Update regarding your appointment:")
        
        html_content = f"""
        <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; border: 1px solid #ddd; padding: 20px; border-radius: 8px;">
                    <h2 style="color: #4A90E2; border-bottom: 2px solid #4A90E2; padding-bottom: 10px;">{subject}</h2>
                    <p>{intro}</p>
                    <table style="width: 100%; margin-top: 15px; border-collapse: collapse;">
                        <tr style="background-color: #f9f9f9;">
                            <td style="padding: 10px; font-weight: bold; width: 120px;">Time (UTC):</td>
                            <td style="padding: 10px;">{time_str}</td>
                        </tr>
                        {f'<tr><td style="padding: 10px; font-weight: bold;">Details:</td><td style="padding: 10px;">{details}</td></tr>' if details else ''}
                    </table>
                    <br>
                    <p style="font-size: 0.9em; color: #777;">Thank you for choosing our services.<br>The {settings.APP_NAME} Team</p>
                </div>
            </body>
        </html>
        """
        
        return await self._send_raw_email(to_email, subject, html_content)

    async def _send_raw_email(self, to_email: str, subject: str, html_body: str) -> bool:
        """Helper to send HTML email using SMTP."""
        if not self.enabled:
            logger.info(f"EMAIL MOCK SEND [To: {to_email} | Subject: '{subject}']")
            logger.debug(f"Email body preview:\n{html_body}")
            return True
            
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = settings.FROM_EMAIL
            msg["To"] = to_email
            
            part = MIMEText(html_body, "html")
            msg.attach(part)
            
            def _sync_smtp():
                with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
                    server.starttls()
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                    server.sendmail(settings.FROM_EMAIL, to_email, msg.as_string())
                    
            # Offloads the blocking SMTP network handshake to the thread pool
            await asyncio.to_thread(_sync_smtp)
            logger.info(f"Sent email successfully to {to_email} with subject: {subject}")
            return True
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {e}")
            return False
