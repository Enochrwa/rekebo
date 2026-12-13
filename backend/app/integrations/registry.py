"""Builds the outbound channel registry from settings (ADR-0006). Shared by API and workers."""

from app.core.channels import ChannelRegistry
from app.core.config import Settings
from app.integrations.console import ConsoleChannel
from app.integrations.sms import AfricasTalkingChannel
from app.integrations.whatsapp import WhatsAppCloudChannel


def build_channel_registry(settings: Settings) -> ChannelRegistry:
    registry = ChannelRegistry()
    if settings.otp_channel == "console":
        registry.register(ConsoleChannel())
    if settings.whatsapp_access_token and settings.whatsapp_phone_number_id:
        registry.register(
            WhatsAppCloudChannel(
                access_token=settings.whatsapp_access_token,
                phone_number_id=settings.whatsapp_phone_number_id,
                api_base=settings.whatsapp_api_base,
            )
        )
    if settings.sms_username and settings.sms_api_key:
        registry.register(
            AfricasTalkingChannel(
                username=settings.sms_username,
                api_key=settings.sms_api_key,
                api_base=settings.sms_api_base,
                sender_id=settings.sms_sender_id,
            )
        )
    if settings.otp_channel != "console" and not registry.has(settings.otp_channel):
        raise RuntimeError(f"OTP_CHANNEL={settings.otp_channel!r} is missing its credentials")
    return registry
