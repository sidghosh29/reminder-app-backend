import os
import httpx

RESEND_API_KEY = os.getenv("RESEND_API_KEY")
RESEND_URL = "https://api.resend.com/emails"
MAIL_FROM = os.getenv("MAIL_FROM")

print(
    f"Emailer initialized with RESEND_API_KEY={RESEND_API_KEY} and MAIL_FROM={MAIL_FROM}")


async def send_email(app, to: str, subject: str, body: str) -> bool:
    print(f"Sending email to {to} with subject '{subject}'")
    headers = {
        "Authorization": f"Bearer {RESEND_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "from": MAIL_FROM,
        "to": [to],
        "subject": subject,
        "html": f"<p>{body}</p>",
    }

    try:
        response = await app.state.http_client.post(
            RESEND_URL,
            json=payload,
            headers=headers,
        )
        response.raise_for_status()
        return True
    except Exception as e:
        print(f"Email send failed: {e}")
        return False
