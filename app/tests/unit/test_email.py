from unittest.mock import MagicMock,patch
from app.core.config import settings
from app.services.email_service import send_email
from app.worker.tasks import send_email_task


@patch("app.services.email_service.smtplib.SMTP")
def test_send_email_success(mock_smtp):
    mock_server = MagicMock()
    mock_smtp.return_value.__enter__.return_value = mock_server

    send_email(
        to_email="test@example.com",
        subject="Test Subject",
        body="<h1>Hello</h1>",
    )

    mock_smtp.assert_called_once_with(
        settings.SMTP_HOST,
        settings.SMTP_PORT,
    )

    mock_server.starttls.assert_called_once()
    mock_server.login.assert_called_once_with(
        settings.SMTP_USERNAME,
        settings.SMTP_PASSWORD,
    )
    mock_server.send_message.assert_called_once()

    message = mock_server.send_message.call_args.args[0]

    assert message["From"] == settings.SMTP_FROM_EMAIL
    assert message["To"] == "test@example.com"
    assert message["Subject"] == "Test Subject"
    assert message.get_content_type() == "text/html"
    assert "<h1>Hello</h1>" in message.get_content()




@patch("app.worker.tasks.send_email")
def test_send_email_task(mock_send_email):

    send_email_task(
        "test@example.com",
        "Test Subject",
        "<h1>Hello</h1>",
    )

    mock_send_email.assert_called_once_with(
        "test@example.com",
        "Test Subject",
        "<h1>Hello</h1>",
    )