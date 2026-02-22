"""
app/services/email_service.py
Sends transactional emails via SMTP or AWS SES.
"""
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


EMAIL_TEMPLATES = {
    "verify_email": {
        "subject": "Verify your email address",
        "html": """
<html><body>
<h2>Welcome to {app_name}!</h2>
<p>Click the link below to verify your email address. This link expires in 24 hours.</p>
<p><a href="{link}" style="background:#4F46E5;color:white;padding:12px 24px;
   text-decoration:none;border-radius:6px;display:inline-block;">Verify Email</a></p>
<p>Or copy this URL into your browser:<br>{link}</p>
<p>If you didn't create an account, please ignore this email.</p>
</body></html>
""",
    },
    "reset_password": {
        "subject": "Reset your password",
        "html": """
<html><body>
<h2>Password Reset Request</h2>
<p>We received a request to reset your password. Click below to choose a new password.
This link expires in 1 hour.</p>
<p><a href="{link}" style="background:#DC2626;color:white;padding:12px 24px;
   text-decoration:none;border-radius:6px;display:inline-block;">Reset Password</a></p>
<p>Or copy this URL into your browser:<br>{link}</p>
<p>If you didn't request this, please ignore this email. Your password won't change.</p>
</body></html>
""",
    },
}


class EmailService:
    async def send_verification_email(self, email: str, token: str) -> None:
        link = f"{settings.FRONTEND_URL}/verify-email?token={token}"
        await self._send(
            to=email,
            template_key="verify_email",
            context={"app_name": settings.APP_NAME, "link": link},
        )
        logger.info("Verification email sent", extra={"to": email})

    async def send_password_reset_email(self, email: str, token: str) -> None:
        link = f"{settings.FRONTEND_URL}/reset-password?token={token}"
        await self._send(
            to=email,
            template_key="reset_password",
            context={"link": link},
        )
        logger.info("Password reset email sent", extra={"to": email})

    async def _send(self, to: str, template_key: str, context: dict) -> None:
        template = EMAIL_TEMPLATES[template_key]
        subject = template["subject"]
        html_body = template["html"].format(**context)

        if settings.EMAIL_PROVIDER == "ses":
            await self._send_ses(to, subject, html_body)
        else:
            await self._send_smtp(to, subject, html_body)

    async def _send_smtp(self, to: str, subject: str, html_body: str) -> None:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{settings.EMAILS_FROM_NAME} <{settings.EMAILS_FROM_EMAIL}>"
        msg["To"] = to
        msg.attach(MIMEText(html_body, "html"))

        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
                server.ehlo()
                server.starttls()
                if settings.SMTP_USER:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(settings.EMAILS_FROM_EMAIL, to, msg.as_string())
        except Exception as e:
            logger.error("SMTP send failed", extra={"to": to, "error": str(e)})
            raise

    async def _send_ses(self, to: str, subject: str, html_body: str) -> None:
        import boto3
        from botocore.exceptions import BotoCoreError, ClientError

        client = boto3.client(
            "ses",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        try:
            client.send_email(
                Source=f"{settings.EMAILS_FROM_NAME} <{settings.EMAILS_FROM_EMAIL}>",
                Destination={"ToAddresses": [to]},
                Message={
                    "Subject": {"Data": subject},
                    "Body": {"Html": {"Data": html_body}},
                },
            )
        except (BotoCoreError, ClientError) as e:
            logger.error("SES send failed", extra={"to": to, "error": str(e)})
            raise
