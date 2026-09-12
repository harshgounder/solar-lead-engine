from __future__ import annotations

import hashlib
import hmac
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Protocol

import requests

from core.economics import OfferAssumptions, build_offer, recommend_capacity_kw
from core.sizing import (
    FALLBACK_SPECIFIC_YIELD_KWH_PER_KW,
    usable_fraction as usable_fraction_for_segment,
)
from flow import route as partner_engine
from flow import store


# ---- merged from backend/app/i18n/messages.py ----
"""
Vernacular message catalogue for the WhatsApp qualification flow.

Adding a language is a data change: add a key to MESSAGES with the same
message keys. Any key missing from a language falls back to English rather
than crashing, so a partial translation ships safely.

Numbers are formatted with the Indian digit grouping (lakh/crore) because
"Rs 1,25,000" reads as money to the buyer and "Rs 125,000" does not.
"""



LANGUAGES = {
    "en": "English",
    "hi": "हिन्दी",
}

DEFAULT_LANGUAGE = "en"


def format_inr(amount: float) -> str:
    """Indian digit grouping: 1234567 -> 12,34,567."""
    try:
        amount = int(round(float(amount)))
    except (TypeError, ValueError):
        return str(amount)

    sign = "-" if amount < 0 else ""
    digits = str(abs(amount))

    if len(digits) <= 3:
        return sign + digits

    last3 = digits[-3:]
    rest = digits[:-3]
    parts = []
    while len(rest) > 2:
        parts.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.insert(0, rest)
    return sign + ",".join(parts + [last3])


MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "ask_language": (
            "Namaste! I am RAAH, your rooftop solar assistant.\n"
            "Please choose your language:\n"
            "1. English\n2. हिन्दी"
        ),
        "ask_segment": (
            "Is this for your *home* or for a *business/factory*?\n"
            "1. Home\n2. Business / Factory / Shop"
        ),
        "ask_ownership": (
            "Do you *own* this roof, or is the property rented?\n"
            "1. I own it\n2. It is rented"
        ),
        "disqualify_rented": (
            "Thank you. A rooftop solar system needs the roof owner's consent, "
            "so we cannot proceed on a rented property right now.\n\n"
            "If you can get written consent from the owner, reply *OWNER OK* "
            "and we will continue. Otherwise we will not trouble you further."
        ),
        "ask_pincode": "Please share your 6-digit *PIN code*.",
        "invalid_pincode": "That does not look like a 6-digit PIN code. Please try again.",
        "ask_roof_area": (
            "Roughly how much *open, shadow-free roof area* do you have, in square feet?\n"
            "A rough number is fine. Reply *DONT KNOW* if you are unsure."
        ),
        "ask_sanctioned_load": (
            "What is the *sanctioned load* on your electricity connection, in kW?\n"
            "You will find it printed on your bill. Reply *DONT KNOW* if unsure."
        ),
        "ask_bills": (
            "Please share your *last 3 monthly electricity bill amounts* in rupees.\n"
            "Example: 1850 2100 1950"
        ),
        "invalid_bills": (
            "I could not read those amounts. Please send 3 numbers separated by spaces.\n"
            "Example: 1850 2100 1950"
        ),
        "ask_gst": (
            "Is your business *GST registered*?\n1. Yes\n2. No"
        ),
        "ask_vintage": "How many *years* has the business been operating?",
        "ask_photo": (
            "Last step: please send a *photo of your roof*, taken from one corner "
            "so most of the roof is visible.\n"
            "This lets us check shadows without sending an engineer to your site."
        ),
        "photo_received": "Photo received. Calculating your solar estimate now...",
        "photo_skipped": "No problem. Calculating with satellite data only...",
        "computing": "Please wait a moment while I run the numbers...",
        "offer_residential": (
            "*Your solar estimate*\n\n"
            "Recommended system: *{capacity} kW*\n"
            "Estimated cost: Rs {gross_capex}\n"
            "PM Surya Ghar subsidy: *- Rs {subsidy}*\n"
            "Your cost after subsidy: Rs {net_capex}\n\n"
            "If you take a loan:\n"
            "Monthly EMI: Rs {emi}\n"
            "Monthly bill savings: Rs {savings}\n"
            "*Net benefit every month: Rs {net_benefit}*\n\n"
            "Payback: about *{payback} years*. After the loan ends, the savings "
            "are entirely yours for 20+ years."
        ),
        "offer_sme": (
            "*Your solar estimate*\n\n"
            "Recommended system: *{capacity} kW*\n"
            "Annual generation: {generation} units\n\n"
            "*Option A - You buy it (CAPEX)*\n"
            "Investment: Rs {gross_capex}\n"
            "Monthly EMI: Rs {emi}\n"
            "Monthly savings: Rs {savings}\n"
            "Net monthly benefit: *Rs {net_benefit}*\n"
            "Year-1 tax saving from accelerated depreciation: Rs {tax_shield}\n"
            "IRR: {irr}% | Payback: {payback} years\n\n"
            "*Option B - Developer owns it (OPEX / PPA)*\n"
            "Your investment: *Rs 0*\n"
            "You pay only Rs {ppa_tariff}/unit instead of Rs {grid_tariff}/unit\n"
            "Net monthly benefit: *Rs {opex_benefit}*\n\n"
            "Our recommendation: *{recommendation}*\n{rationale}"
        ),
        "ask_consent": (
            "Before we begin: to give you a solar estimate I will need to "
            "process the details you send me (your PIN code, roof and bill "
            "details). Shall I continue?\n1. Yes, please\n2. Not right now"
        ),
        "consent_refused": (
            "No problem. I will not save any of your details and will not "
            "contact you. If you change your mind, reply *RESTART*."
        ),
        "routed": (
            "Done. *{partner}* will contact you within {sla_hours} hours.\n"
            "Your reference number is *{lead_id}*.\n\n"
            "If nobody contacts you in that time, reply *NO CONTACT* and we will "
            "escalate it immediately."
        ),
        "no_partner": (
            "You are qualified, but we do not yet have a certified installer in "
            "PIN code {pincode}. We have added you to the waiting list and will "
            "reach out as soon as a partner is onboarded. Reference: *{lead_id}*"
        ),
        "declined": (
            "Understood. Your estimate is saved under reference *{lead_id}*.\n"
            "Reply *RESUME* any time and we will pick up from here."
        ),
        "dropped_unviable": (
            "Thank you for your time. Based on what you have shared, a rooftop "
            "solar system would not pay for itself at your site right now.\n\n"
            "Main reason: {reason}\n\n"
            "We would rather tell you this now than send someone to sell you "
            "something that does not work. If your electricity usage grows, "
            "reply *CHECK AGAIN*."
        ),
        "fallback": (
            "Sorry, I did not understand that. {retry}\n\n"
            "Reply *RESTART* to begin again or *HELP* to speak to a person."
        ),
        "restart": "Starting over.",
        "help": (
            "A team member will call you shortly. You can also reach us on "
            "the number in our profile."
        ),
        "resume": "Welcome back. Let us continue from where we stopped.",
        "session_expired": (
            "It has been a while, so I will start fresh to make sure the numbers "
            "are current."
        ),
        "escalated": (
            "Thank you for flagging it. We have escalated reference *{lead_id}* "
            "to our partner manager. Someone will call you within "
            "{sla_hours} hours."
        ),
        "dont_know_ack": "No problem, I will estimate that from satellite data.",
    },

    "hi": {
        "ask_language": (
            "नमस्ते! मैं RAAH हूँ, आपका सोलर सहायक।\n"
            "कृपया अपनी भाषा चुनें:\n"
            "1. English\n2. हिन्दी"
        ),
        "ask_segment": (
            "यह आपके *घर* के लिए है या *व्यापार/फैक्ट्री* के लिए?\n"
            "1. घर\n2. व्यापार / फैक्ट्री / दुकान"
        ),
        "ask_ownership": (
            "क्या यह छत *आपकी अपनी* है या किराये की संपत्ति है?\n"
            "1. अपनी है\n2. किराये की है"
        ),
        "disqualify_rented": (
            "धन्यवाद। सोलर सिस्टम लगाने के लिए छत के मालिक की अनुमति ज़रूरी है, "
            "इसलिए किराये की संपत्ति पर हम अभी आगे नहीं बढ़ सकते।\n\n"
            "अगर आप मालिक से लिखित अनुमति ले सकते हैं, तो *OWNER OK* लिखकर भेजें।"
        ),
        "ask_pincode": "कृपया अपना 6 अंकों का *पिन कोड* भेजें।",
        "invalid_pincode": "यह 6 अंकों का पिन कोड नहीं लग रहा। कृपया दोबारा भेजें।",
        "ask_roof_area": (
            "आपकी छत पर लगभग कितनी *खाली, बिना छाया वाली जगह* है (वर्ग फुट में)?\n"
            "अंदाज़ा भी चलेगा। पता न हो तो *DONT KNOW* लिखें।"
        ),
        "ask_sanctioned_load": (
            "आपके बिजली कनेक्शन का *स्वीकृत भार (sanctioned load)* कितना kW है?\n"
            "यह आपके बिल पर लिखा होता है। पता न हो तो *DONT KNOW* लिखें।"
        ),
        "ask_bills": (
            "कृपया अपने *पिछले 3 महीनों के बिजली बिल* रुपये में भेजें।\n"
            "उदाहरण: 1850 2100 1950"
        ),
        "invalid_bills": (
            "मैं वे राशियाँ नहीं पढ़ पाया। कृपया 3 संख्याएँ स्पेस देकर भेजें।\n"
            "उदाहरण: 1850 2100 1950"
        ),
        "ask_gst": "क्या आपका व्यापार *GST रजिस्टर्ड* है?\n1. हाँ\n2. नहीं",
        "ask_vintage": "आपका व्यापार कितने *वर्षों* से चल रहा है?",
        "ask_photo": (
            "आख़िरी कदम: कृपया अपनी *छत की एक फ़ोटो* भेजें, किसी एक कोने से ली हुई "
            "ताकि ज़्यादातर छत दिखे।\n"
            "इससे हम बिना इंजीनियर भेजे छाया की जाँच कर लेंगे।"
        ),
        "photo_received": "फ़ोटो मिल गई। अब आपका सोलर अनुमान निकाल रहा हूँ...",
        "photo_skipped": "कोई बात नहीं। सैटेलाइट डेटा से गणना कर रहा हूँ...",
        "computing": "कृपया एक क्षण रुकें, मैं गणना कर रहा हूँ...",
        "offer_residential": (
            "*आपका सोलर अनुमान*\n\n"
            "सुझाया गया सिस्टम: *{capacity} kW*\n"
            "अनुमानित लागत: ₹{gross_capex}\n"
            "पीएम सूर्य घर सब्सिडी: *- ₹{subsidy}*\n"
            "सब्सिडी के बाद आपकी लागत: ₹{net_capex}\n\n"
            "यदि आप लोन लेते हैं:\n"
            "मासिक EMI: ₹{emi}\n"
            "बिल में मासिक बचत: ₹{savings}\n"
            "*हर महीने शुद्ध लाभ: ₹{net_benefit}*\n\n"
            "लागत वसूली: लगभग *{payback} साल*। लोन ख़त्म होने के बाद 20+ साल तक "
            "पूरी बचत आपकी।"
        ),
        "offer_sme": (
            "*आपका सोलर अनुमान*\n\n"
            "सुझाया गया सिस्टम: *{capacity} kW*\n"
            "वार्षिक उत्पादन: {generation} यूनिट\n\n"
            "*विकल्प A - आप ख़रीदें (CAPEX)*\n"
            "निवेश: ₹{gross_capex}\n"
            "मासिक EMI: ₹{emi}\n"
            "मासिक बचत: ₹{savings}\n"
            "शुद्ध मासिक लाभ: *₹{net_benefit}*\n"
            "पहले साल त्वरित मूल्यह्रास से कर बचत: ₹{tax_shield}\n"
            "IRR: {irr}% | लागत वसूली: {payback} साल\n\n"
            "*विकल्प B - डेवलपर का स्वामित्व (OPEX / PPA)*\n"
            "आपका निवेश: *₹0*\n"
            "आप ₹{grid_tariff}/यूनिट की जगह केवल ₹{ppa_tariff}/यूनिट देंगे\n"
            "शुद्ध मासिक लाभ: *₹{opex_benefit}*\n\n"
            "हमारी सलाह: *{recommendation}*\n{rationale}"
        ),
        "ask_consent": (
            "शुरू करने से पहले: सोलर अनुमान देने के लिए मैं आपकी भेजी जानकारी "
            "(पिन कोड, छत और बिल का विवरण) संसाधित करूँगा। क्या मैं आगे बढ़ूँ?\n"
            "1. हाँ, ज़रूर\n2. अभी नहीं"
        ),
        "consent_refused": (
            "कोई बात नहीं। मैं आपकी कोई जानकारी नहीं रखूँगा और संपर्क नहीं करूँगा। "
            "मन बदलें तो *RESTART* लिखें।"
        ),
        "routed": (
            "हो गया। *{partner}* आपसे {sla_hours} घंटे के भीतर संपर्क करेंगे।\n"
            "आपका संदर्भ नंबर: *{lead_id}*\n\n"
            "अगर उस समय में कोई संपर्क न करे तो *NO CONTACT* लिखकर भेजें।"
        ),
        "no_partner": (
            "आप योग्य हैं, लेकिन पिन कोड {pincode} में अभी हमारा प्रमाणित इंस्टॉलर "
            "नहीं है। हमने आपको प्रतीक्षा सूची में जोड़ दिया है। संदर्भ: *{lead_id}*"
        ),
        "declined": (
            "ठीक है। आपका अनुमान संदर्भ *{lead_id}* के तहत सुरक्षित है।\n"
            "जब चाहें *RESUME* लिखकर आगे बढ़ सकते हैं।"
        ),
        "dropped_unviable": (
            "आपके समय के लिए धन्यवाद। आपने जो जानकारी दी उसके आधार पर, अभी आपकी "
            "जगह पर सोलर सिस्टम अपनी लागत नहीं निकाल पाएगा।\n\n"
            "मुख्य कारण: {reason}\n\n"
            "हम आपको अभी सच बताना बेहतर समझते हैं बजाय किसी को भेजकर ऐसी चीज़ "
            "बेचने के जो काम न करे। बिजली खपत बढ़े तो *CHECK AGAIN* लिखें।"
        ),
        "fallback": (
            "क्षमा करें, मैं समझ नहीं पाया। {retry}\n\n"
            "दोबारा शुरू करने के लिए *RESTART* या किसी व्यक्ति से बात करने के लिए "
            "*HELP* लिखें।"
        ),
        "restart": "फिर से शुरू कर रहे हैं।",
        "help": "हमारी टीम का सदस्य जल्द ही आपको कॉल करेगा।",
        "resume": "वापस स्वागत है। जहाँ रुके थे वहीं से आगे बढ़ते हैं।",
        "session_expired": (
            "काफ़ी समय हो गया, इसलिए मैं नए सिरे से शुरू कर रहा हूँ ताकि आँकड़े "
            "ताज़ा रहें।"
        ),
        "escalated": (
            "बताने के लिए धन्यवाद। संदर्भ *{lead_id}* को हमने पार्टनर मैनेजर तक "
            "पहुँचा दिया है। {sla_hours} घंटे में कॉल आएगी।"
        ),
        "dont_know_ack": "कोई बात नहीं, मैं सैटेलाइट डेटा से अनुमान लगा लूँगा।",
    },



}


def t(language: str, key: str, **kwargs) -> str:
    """
    Translate. Falls back to English for a missing key or language so a
    partial translation never breaks the conversation.
    """
    language = (language or DEFAULT_LANGUAGE).lower()
    bundle = MESSAGES.get(language, MESSAGES[DEFAULT_LANGUAGE])
    template = bundle.get(key) or MESSAGES[DEFAULT_LANGUAGE].get(key, key)

    if not kwargs:
        return template
    try:
        return template.format(**kwargs)
    except KeyError:
        return template


# Reasons shown when a lead is dropped. Kept separate from the flow so the
# customer-facing wording can be tuned without touching decision logic.
DROP_REASONS = {
    "en": {
        "rented_roof": "the roof is rented and owner consent is not available",
        "low_consumption": "your electricity usage is too low for the system to pay back",
        "tiny_roof": "the available shadow-free roof area is too small for a viable system",
        "heavy_shading": "too much of the roof is in shadow through the day",
        "poor_economics": "the payback period is longer than we consider fair to recommend",
        "emi_exceeds_savings": "the monthly EMI would be higher than your monthly savings",
    },
    "hi": {
        "rented_roof": "छत किराये की है और मालिक की अनुमति उपलब्ध नहीं है",
        "low_consumption": "आपकी बिजली खपत इतनी कम है कि लागत वसूल नहीं होगी",
        "tiny_roof": "बिना छाया वाली छत की जगह इतनी कम है कि सिस्टम व्यवहार्य नहीं",
        "heavy_shading": "दिन भर छत का बड़ा हिस्सा छाया में रहता है",
        "poor_economics": "लागत वसूली की अवधि इतनी लंबी है कि सुझाव देना उचित नहीं",
        "emi_exceeds_savings": "मासिक EMI आपकी मासिक बचत से ज़्यादा होगी",
    },
}


def drop_reason(language: str, code: str) -> str:
    language = (language or DEFAULT_LANGUAGE).lower()
    bundle = DROP_REASONS.get(language, DROP_REASONS[DEFAULT_LANGUAGE])
    return bundle.get(code) or DROP_REASONS[DEFAULT_LANGUAGE].get(code, code)


# ---- merged from backend/app/providers/whatsapp_client.py ----
"""
WhatsApp transport adapters.

The flow engine is transport-agnostic. This module is the only place that
knows about Meta's Cloud API, so a switch to Gupshup/Twilio/AiSensy means
writing one new class here.
"""










GRAPH_VERSION = os.getenv("WHATSAPP_GRAPH_VERSION", "v21.0")


class WhatsAppClient(Protocol):
    def send_text(self, to: str, body: str) -> dict: ...
    def download_media(self, media_id: str) -> str | None: ...


class ConsoleWhatsAppClient:
    """
    Demo/offline adapter. Records outbound messages instead of sending them
    so the whole funnel is demonstrable without a Meta Business account.
    """

    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send_text(self, to: str, body: str) -> dict:
        record = {"to": to, "body": body, "channel": "console"}
        self.sent.append(record)
        return {"status": "logged", **record}

    def download_media(self, media_id: str) -> str | None:
        return f"console://media/{media_id}"


class MetaCloudWhatsAppClient:
    """Meta WhatsApp Cloud API adapter."""

    def __init__(
        self,
        access_token: str | None = None,
        phone_number_id: str | None = None,
        timeout: int = 15,
    ) -> None:
        self.access_token = access_token or os.getenv("WHATSAPP_ACCESS_TOKEN", "")
        self.phone_number_id = phone_number_id or os.getenv(
            "WHATSAPP_PHONE_NUMBER_ID", ""
        )
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.access_token and self.phone_number_id)

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def send_text(self, to: str, body: str) -> dict:
        if not self.configured:
            return {"status": "not_configured",
                    "detail": "WHATSAPP_ACCESS_TOKEN / PHONE_NUMBER_ID missing"}

        url = (
            f"https://graph.facebook.com/{GRAPH_VERSION}/"
            f"{self.phone_number_id}/messages"
        )
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            # Our own message bodies, never user-supplied -> no preview risk.
            "text": {"preview_url": False, "body": body},
        }
        try:
            response = requests.post(
                url, json=payload, headers=self._headers(), timeout=self.timeout
            )
            response.raise_for_status()
            return {"status": "sent", "response": response.json()}
        except requests.RequestException as exc:
            return {"status": "failed", "error": str(exc)}

    def download_media(self, media_id: str) -> str | None:
        """Resolve a media id to a temporary download URL."""
        if not self.configured:
            return None
        try:
            meta = requests.get(
                f"https://graph.facebook.com/{GRAPH_VERSION}/{media_id}",
                headers={"Authorization": f"Bearer {self.access_token}"},
                timeout=self.timeout,
            )
            meta.raise_for_status()
            return meta.json().get("url")
        except requests.RequestException:
            return None


def verify_signature(app_secret: str, raw_body: bytes, header: str | None) -> bool:
    """
    Validate X-Hub-Signature-256. Without this anyone who learns the URL can
    inject fake leads and fake qualification answers.
    """
    if not app_secret:
        return True  # unset in dev; enforce in production via env
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(
        app_secret.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1])


def parse_webhook(payload: dict[str, Any]) -> list[dict]:
    """
    Flatten a Meta Cloud API webhook into simple message dicts.

    Real payloads nest as entry[].changes[].value.messages[]. The previous
    flat schema would never have bound against a live webhook.
    """
    messages: list[dict] = []

    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}

            # Delivery/read receipts: useful for SLA, not for the flow.
            for status in value.get("statuses", []) or []:
                messages.append({
                    "kind": "status",
                    "message_id": status.get("id"),
                    "phone": status.get("recipient_id"),
                    "status": status.get("status"),
                    "timestamp": status.get("timestamp"),
                })

            for message in value.get("messages", []) or []:
                record = {
                    "kind": "message",
                    "message_id": message.get("id"),
                    "phone": message.get("from"),
                    "timestamp": message.get("timestamp"),
                    "type": message.get("type"),
                    "text": None,
                    "media_id": None,
                    "media_type": None,
                }

                mtype = message.get("type")
                if mtype == "text":
                    record["text"] = (message.get("text") or {}).get("body")
                elif mtype in {"image", "document"}:
                    media = message.get(mtype) or {}
                    record["media_id"] = media.get("id")
                    record["media_type"] = media.get("mime_type")
                    record["text"] = media.get("caption")
                elif mtype == "interactive":
                    interactive = message.get("interactive") or {}
                    reply = (
                        interactive.get("button_reply")
                        or interactive.get("list_reply")
                        or {}
                    )
                    record["text"] = reply.get("id") or reply.get("title")
                elif mtype == "button":
                    record["text"] = (message.get("button") or {}).get("text")
                elif mtype == "location":
                    location = message.get("location") or {}
                    record["latitude"] = location.get("latitude")
                    record["longitude"] = location.get("longitude")
                    record["text"] = location.get("address")

                messages.append(record)

    return messages


_client: WhatsAppClient | None = None


def get_client() -> WhatsAppClient:
    global _client
    if _client is None:
        meta = MetaCloudWhatsAppClient()
        _client = meta if meta.configured else ConsoleWhatsAppClient()
    return _client


def set_client(client: WhatsAppClient) -> None:
    global _client
    _client = client


# ---- merged from backend/app/engines/whatsapp_flow.py ----
"""
Vernacular WhatsApp qualification flow.

Design rules, taken straight from the problem statement:

1. Disqualifiers first. Ownership is asked before anything expensive is
   computed, because a rented roof kills the deal regardless of how good
   the irradiance is. Cheap questions that can end the conversation go
   before costly ones that cannot.
2. Drop out unviable leads without a field visit, and tell the customer
   the real reason. A clean "no" now is cheaper than a truck roll later.
3. Every reply is pure: handle_message() returns the outbound messages and
   the new state. It never touches the network, so the whole funnel is
   unit-testable without a WhatsApp account.
"""
























SESSION_TTL_HOURS = 72

# ------------------------------ states -------------------------------

ASK_LANGUAGE = "ask_language"
ASK_SEGMENT = "ask_segment"
ASK_OWNERSHIP = "ask_ownership"
ASK_PINCODE = "ask_pincode"
ASK_ROOF_AREA = "ask_roof_area"
ASK_SANCTIONED_LOAD = "ask_sanctioned_load"
ASK_BILLS = "ask_bills"
ASK_GST = "ask_gst"
ASK_VINTAGE = "ask_vintage"
ASK_PHOTO = "ask_photo"
ASK_CONSENT = "ask_consent"
DONE = "done"
DROPPED = "dropped"
PARKED = "parked"

LANGUAGE_BY_INDEX = ["en", "hi"]

# ---------------------------- parsing --------------------------------

AFFIRMATIVE = {
    "1", "yes", "y", "ok", "okay", "yeah", "yep", "own", "owned", "sure",
    "haan", "ha", "han", "हाँ", "हा",
}
NEGATIVE = {
    "2", "no", "n", "nope", "rent", "rented", "not", "nahi", "nahin",
    "नहीं",
}
DONT_KNOW = {
    "dont know", "don't know", "dontknow", "idk", "not sure", "no idea",
    "pata nahi", "पता नहीं", "skip",
}

CMD_RESTART = {"restart", "reset", "start over", "फिर से"}
CMD_HELP = {"help", "support", "agent", "मदद"}
CMD_RESUME = {"resume", "continue", "आगे"}
CMD_NO_CONTACT = {"no contact", "nocontact", "no call", "koi call nahi"}
CMD_CHECK_AGAIN = {"check again", "checkagain", "recheck"}
CMD_OWNER_OK = {"owner ok", "ownerok", "owner consent", "malik ok"}


def _normalise(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def _choice(text: str) -> int | None:
    """Extract a 1-based menu choice."""
    stripped = _normalise(text)
    match = re.match(r"^([1-9])\b", stripped)
    return int(match.group(1)) if match else None


def _is_yes(text: str) -> bool | None:
    stripped = _normalise(text)
    if stripped in AFFIRMATIVE:
        return True
    if stripped in NEGATIVE:
        return False
    return None


def _is_dont_know(text: str) -> bool:
    return _normalise(text) in DONT_KNOW


def _number(text: str) -> float | None:
    """First number in the message, tolerating commas and units."""
    cleaned = (text or "").replace(",", "")
    match = re.search(r"(\d+(?:\.\d+)?)", cleaned)
    return float(match.group(1)) if match else None


def _numbers(text: str) -> list[float]:
    cleaned = (text or "").replace(",", "")
    return [float(n) for n in re.findall(r"\d+(?:\.\d+)?", cleaned)]


def _pincode(text: str) -> str | None:
    match = re.search(r"\b(\d{6})\b", (text or "").replace(" ", ""))
    return match.group(1) if match else None


# ------------------------- flow configuration ------------------------

@dataclass
class FlowConfig:
    # Screening thresholds. A lead failing any of these is dropped
    # in-conversation rather than sent to a field team.
    min_capacity_kw: float = 1.0
    min_monthly_consumption_kwh_residential: float = 100.0
    min_monthly_consumption_kwh_ci: float = 500.0
    max_payback_years: float = 8.0
    require_positive_net_monthly: bool = True

    # Roof area -> capacity
    sqft_per_kw: float = 90.0

    # Fallback roof area when the customer does not know (sq ft)
    assumed_roof_sqft_residential: float = 600.0
    assumed_roof_sqft_ci: float = 5000.0

    # D3. Last-resort fallback only, never the planning value.
    default_specific_yield_kwh_per_kw: float = FALLBACK_SPECIFIC_YIELD_KWH_PER_KW
    # D6. The marginal rate for a household above 500 kWh.
    default_tariff_residential: float = 7.5
    default_tariff_ci: float = 9.0

    assumptions: OfferAssumptions = field(default_factory=OfferAssumptions)


DEFAULT_CONFIG = FlowConfig()

# An estimator resolves site-specific solar and tariff inputs for a
# pincode. The default is a coarse national fallback; wire the real one
# (module 1-2 building footprints + solar_engine) via set_estimator().
Estimator = Callable[[dict], dict]


def _default_estimator(context: dict) -> dict:
    return {
        "specific_yield_kwh_per_kw": DEFAULT_CONFIG.default_specific_yield_kwh_per_kw,
        "tariff_rs_kwh": (
            DEFAULT_CONFIG.default_tariff_residential
            if context.get("segment") == "residential"
            else DEFAULT_CONFIG.default_tariff_ci
        ),
        "state": None,
        "latitude": None,
        "longitude": None,
        "shading_loss_pct": 12.0,
        "source": "national_fallback",
    }


_estimator: Estimator | None = None
_estimator_explicit = False


def set_estimator(fn: Estimator) -> None:
    """Inject a custom geo/solar estimator."""
    global _estimator, _estimator_explicit
    _estimator = fn
    _estimator_explicit = True


def _resolve_estimator() -> Estimator:
    """
    Lazily build the real pincode-backed estimator on first use.

    Deliberately not left to application startup: a lifespan hook is
    skipped by TestClient and by any script that imports the flow
    directly, which silently downgrades every lead to the national
    fallback. Resolving here means the flow behaves the same however it
    is entered.
    """
    global _estimator
    if _estimator is not None:
        return _estimator
    try:
        from flow.ingest import build_estimator
        _estimator = build_estimator()
    except Exception:
        _estimator = _default_estimator
    return _estimator


# ----------------------------- messages ------------------------------

@dataclass
class Reply:
    messages: list[str]
    state: str
    lead_id: str | None = None
    context: dict[str, Any] = field(default_factory=dict)
    terminal: bool = False


def _msg(*parts: str) -> list[str]:
    return [p for p in parts if p]


# ------------------------------ session ------------------------------

def _new_session(phone: str) -> dict:
    return {
        "phone": phone,
        "state": ASK_LANGUAGE,
        "language": DEFAULT_LANGUAGE,
        "lead_id": None,
        "context": {"retries": 0},
    }


def _expired(session: dict) -> bool:
    updated = session.get("updated_at")
    if not updated:
        return False
    try:
        last = datetime.fromisoformat(updated.replace("Z", "+00:00"))
    except ValueError:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - last > timedelta(hours=SESSION_TTL_HOURS)


# ------------------------- main entry point --------------------------

def handle_message(
    phone: str,
    text: str | None = None,
    media_url: str | None = None,
    media_type: str | None = None,
    config: FlowConfig = DEFAULT_CONFIG,
) -> Reply:
    """
    Advance the conversation by one turn. Pure with respect to the network;
    reads and writes only the store.
    """
    session = store.get_session(phone)

    if session and _expired(session) and session["state"] not in {DONE, DROPPED}:
        language = session.get("language") or DEFAULT_LANGUAGE
        session = _new_session(phone)
        session["language"] = language
        store.save_session(session)
        return _emit(session, _msg(
            t(language, "session_expired"), t(language, "ask_language")
        ), ASK_LANGUAGE)

    if session is None:
        session = _new_session(phone)
        store.save_session(session)
        return _emit(session, _msg(t(DEFAULT_LANGUAGE, "ask_language")), ASK_LANGUAGE)

    language = session.get("language") or DEFAULT_LANGUAGE
    context = session.get("context") or {}
    stripped = _normalise(text)

    # ---- global commands, valid in any state ----
    if stripped in CMD_RESTART:
        language = session.get("language") or DEFAULT_LANGUAGE
        session = _new_session(phone)
        session["language"] = language
        store.save_session(session)
        return _emit(session, _msg(
            t(language, "restart"), t(language, "ask_language")
        ), ASK_LANGUAGE)

    if stripped in CMD_HELP:
        store.record_event("human_handoff_requested", phone=phone,
                           lead_id=session.get("lead_id"))
        return _emit(session, _msg(t(language, "help")), session["state"])

    if stripped in CMD_NO_CONTACT and session.get("lead_id"):
        lead_id = session["lead_id"]
        store.record_event("contact_sla_complaint", lead_id=lead_id, phone=phone)
        return _emit(session, _msg(
            t(language, "escalated", lead_id=lead_id, sla_hours=4)
        ), session["state"])

    if stripped in CMD_RESUME and session["state"] == PARKED:
        session["state"] = ASK_CONSENT
        store.save_session(session)
        return _emit(session, _msg(
            t(language, "resume"), t(language, "ask_consent")
        ), ASK_CONSENT)

    if stripped in CMD_CHECK_AGAIN and session["state"] == DROPPED:
        language = session.get("language") or DEFAULT_LANGUAGE
        had_consent = (
            session.get("context") or {}
        ).get("consent_given") is True
        session = _new_session(phone)
        session["language"] = language
        # Do not walk a consent-refused session into data collection; send it
        # back to the consent gate instead. A drop after consent resumes at
        # the point that produced the drop.
        if had_consent:
            session["state"] = ASK_SEGMENT
            store.save_session(session)
            return _emit(session, _msg(t(language, "ask_segment")),
                         ASK_SEGMENT)
        session["state"] = ASK_CONSENT
        store.save_session(session)
        return _emit(session, _msg(t(language, "ask_consent")), ASK_CONSENT)

    if stripped in CMD_OWNER_OK and session["state"] == DROPPED:
        context["owned_roof"] = True
        context["owner_consent_declared"] = True
        session["context"] = context
        session["state"] = ASK_PINCODE
        store.save_session(session)
        store.record_event("owner_consent_declared", phone=phone)
        return _emit(session, _msg(t(language, "ask_pincode")), ASK_PINCODE)

    state = session["state"]

    if state in {DONE, DROPPED, PARKED}:
        # Conversation has concluded; stay quiet rather than restarting
        # an unwanted funnel, but leave the documented escape hatches.
        return _emit(session, [], state, terminal=True)

    handler = _HANDLERS.get(state)
    if handler is None:
        return _emit(session, _msg(t(language, "fallback", retry="")), state)

    return handler(session, text, stripped, media_url, media_type, config)


def _emit(session, messages, state, terminal=False, lead_id=None) -> Reply:
    for body in messages:
        store.log_message(session["phone"], "outbound", body)
    return Reply(
        messages=messages,
        state=state,
        lead_id=lead_id or session.get("lead_id"),
        context=session.get("context", {}),
        terminal=terminal,
    )


def _advance(session, state, messages, config=None) -> Reply:
    session["state"] = state
    session["context"]["retries"] = 0
    store.save_session(session)
    return _emit(session, messages, state)


def _retry(session, prompt_key, language, **kwargs) -> Reply:
    """
    Re-ask after an unparseable reply. After three failures the lead is
    handed to a human instead of looping the customer forever.
    """
    context = session["context"]
    context["retries"] = context.get("retries", 0) + 1

    if context["retries"] >= 3:
        store.save_session(session)
        store.record_event("human_handoff_auto", phone=session["phone"],
                           payload={"stuck_at": session["state"]})
        return _emit(session, _msg(t(language, "help")), session["state"])

    store.save_session(session)
    retry_text = t(language, prompt_key, **kwargs)
    return _emit(session, _msg(t(language, "fallback", retry=retry_text)),
                 session["state"])


# ---------------------------- handlers -------------------------------

def _h_language(session, text, stripped, media_url, media_type, config):
    choice = _choice(stripped)
    language = None

    if choice and 1 <= choice <= len(LANGUAGE_BY_INDEX):
        language = LANGUAGE_BY_INDEX[choice - 1]
    else:
        for code, name in LANGUAGES.items():
            if stripped in {code, name.lower()}:
                language = code
                break

    if not language:
        return _retry(session, "ask_language", session.get("language", DEFAULT_LANGUAGE))

    session["language"] = language
    # W3. Consent comes before any personal field is collected. Under the
    # DPDP Act the notice and purpose come first, so this is the second
    # question, immediately after the language choice.
    return _advance(session, ASK_CONSENT, _msg(t(language, "ask_consent")))


def _h_segment(session, text, stripped, media_url, media_type, config):
    language = session["language"]
    choice = _choice(stripped)

    if choice == 1 or "home" in stripped or "घर" in stripped or "வீடு" in stripped:
        segment = "residential"
    elif choice == 2 or any(
        w in stripped for w in ("business", "factory", "shop", "office",
                                "व्यापार", "फैक्ट्री", "दुकान", "કારખાન")
    ):
        segment = "commercial"
    else:
        return _retry(session, "ask_segment", language)

    session["context"]["segment"] = segment
    return _advance(session, ASK_OWNERSHIP, _msg(t(language, "ask_ownership")))


def _h_ownership(session, text, stripped, media_url, media_type, config):
    language = session["language"]
    answer = _is_yes(stripped)

    if answer is None:
        return _retry(session, "ask_ownership", language)

    if answer is False:
        # The cheapest possible disqualification: no engineer dispatched,
        # no solar calculation run, and the customer is told exactly why.
        session["context"]["owned_roof"] = False
        session["state"] = DROPPED
        store.save_session(session)
        store.record_event("dropped_in_conversation", phone=session["phone"],
                           payload={"reason": "rented_roof", "stage": "ownership"})
        return _emit(session, _msg(t(language, "disqualify_rented")),
                     DROPPED, terminal=True)

    session["context"]["owned_roof"] = True
    return _advance(session, ASK_PINCODE, _msg(t(language, "ask_pincode")))


def _h_pincode(session, text, stripped, media_url, media_type, config):
    language = session["language"]
    pincode = _pincode(text or "")

    if not pincode:
        return _retry(session, "invalid_pincode", language)

    session["context"]["pincode"] = pincode
    return _advance(session, ASK_ROOF_AREA, _msg(t(language, "ask_roof_area")))


def _h_roof_area(session, text, stripped, media_url, media_type, config):
    language = session["language"]
    segment = session["context"].get("segment", "residential")

    if _is_dont_know(stripped):
        assumed = (
            config.assumed_roof_sqft_residential
            if segment == "residential"
            else config.assumed_roof_sqft_ci
        )
        session["context"]["roof_area_sqft"] = assumed
        session["context"]["roof_area_assumed"] = True
        return _advance(session, ASK_SANCTIONED_LOAD, _msg(
            t(language, "dont_know_ack"), t(language, "ask_sanctioned_load")
        ))

    area = _number(text or "")
    if area is None or area <= 0:
        return _retry(session, "ask_roof_area", language)

    session["context"]["roof_area_sqft"] = area
    session["context"]["roof_area_assumed"] = False
    return _advance(session, ASK_SANCTIONED_LOAD,
                    _msg(t(language, "ask_sanctioned_load")))


def _h_sanctioned_load(session, text, stripped, media_url, media_type, config):
    language = session["language"]

    if _is_dont_know(stripped):
        session["context"]["sanctioned_load_kw"] = None
        return _advance(session, ASK_BILLS, _msg(
            t(language, "dont_know_ack"), t(language, "ask_bills")
        ))

    load = _number(text or "")
    if load is None or load <= 0:
        return _retry(session, "ask_sanctioned_load", language)

    session["context"]["sanctioned_load_kw"] = load
    return _advance(session, ASK_BILLS, _msg(t(language, "ask_bills")))


def _h_bills(session, text, stripped, media_url, media_type, config):
    language = session["language"]
    bills = [b for b in _numbers(text or "") if b > 0]

    if not bills:
        return _retry(session, "invalid_bills", language)

    session["context"]["bills"] = bills[:3]
    session["context"]["bill_count"] = len(bills[:3])

    if session["context"].get("segment") == "residential":
        return _advance(session, ASK_PHOTO, _msg(t(language, "ask_photo")))
    return _advance(session, ASK_GST, _msg(t(language, "ask_gst")))


def _h_gst(session, text, stripped, media_url, media_type, config):
    language = session["language"]
    answer = _is_yes(stripped)

    if answer is None:
        return _retry(session, "ask_gst", language)

    session["context"]["gst_registered"] = answer
    return _advance(session, ASK_VINTAGE, _msg(t(language, "ask_vintage")))


def _h_vintage(session, text, stripped, media_url, media_type, config):
    language = session["language"]

    if _is_dont_know(stripped):
        session["context"]["business_vintage_years"] = None
    else:
        years = _number(text or "")
        if years is None:
            return _retry(session, "ask_vintage", language)
        session["context"]["business_vintage_years"] = years

    return _advance(session, ASK_PHOTO, _msg(t(language, "ask_photo")))


def _h_photo(session, text, stripped, media_url, media_type, config):
    language = session["language"]
    context = session["context"]

    if media_url:
        context["roof_photo_url"] = media_url
        context["roof_photo_uploaded"] = True
        ack = t(language, "photo_received")
    elif _is_dont_know(stripped) or _is_yes(stripped) is False:
        context["roof_photo_uploaded"] = False
        ack = t(language, "photo_skipped")
    else:
        return _retry(session, "ask_photo", language)

    store.save_session(session)
    return _build_and_send_offer(session, ack, config)


def _h_consent(session, text, stripped, media_url, media_type, config):
    """W3. The front-door consent gate, before any personal field is asked.

    A refusal ends the session at once. No lead is created and no personal
    field has been captured, which is the DPDP requirement that notice and
    purpose come before collection.
    """
    language = session["language"]
    answer = _is_yes(stripped)

    if answer is None:
        return _retry(session, "ask_consent", language)

    if answer is False:
        session["context"]["consent_given"] = False
        session["state"] = DROPPED
        store.save_session(session)
        store.record_event("consent_declined", phone=session["phone"])
        return _emit(session, _msg(t(language, "consent_refused")),
                     DROPPED, terminal=True)

    session["context"]["consent_given"] = True
    store.record_event("consent_given", phone=session["phone"])
    return _advance(session, ASK_SEGMENT, _msg(t(language, "ask_segment")))


def _route_lead(session, context, lead_id) -> str:
    """Route a consented, qualified lead and return the final message."""
    language = session["language"]
    lead = store.get_lead(lead_id) if lead_id else None

    routing = partner_engine.route_lead(
        lead_id=lead_id,
        segment=context.get("segment", "residential"),
        capacity_kw=context.get("capacity_kw", 0),
        pincode=context.get("pincode"),
        latitude=context.get("latitude"),
        longitude=context.get("longitude"),
    )

    if lead:
        lead["status"] = "assigned" if routing["routed"] else "awaiting_partner"
        lead["partner_id"] = routing.get("partner_id")
        store.upsert_lead(lead)

    if not routing["routed"]:
        return t(language, "no_partner",
                 pincode=context.get("pincode"), lead_id=lead_id)

    return t(language, "routed",
             partner=routing["partner_name"],
             sla_hours=int(routing["contact_sla_hours"]),
             lead_id=lead_id)


# ------------------------- offer construction ------------------------

def _build_and_send_offer(session, ack: str, config: FlowConfig) -> Reply:
    """
    Run the viability + financing screen, then either drop the lead with a
    reason or return the instant offer.
    """
    language = session["language"]
    context = session["context"]
    segment = context.get("segment", "residential")

    site = _resolve_estimator()(context)
    context.update({
        "specific_yield_kwh_per_kw": site["specific_yield_kwh_per_kw"],
        "tariff_rs_kwh": site["tariff_rs_kwh"],
        "latitude": site.get("latitude"),
        "longitude": site.get("longitude"),
        "estimator_source": site.get("source"),
        "discom": site.get("discom"),
    })

    tariff = float(site["tariff_rs_kwh"])
    specific_yield = float(site["specific_yield_kwh_per_kw"])
    shading_loss = float(site.get("shading_loss_pct") or 0)

    # Roof area -> installable capacity. D4. The usable fraction has one
    # home in core.sizing.
    usable_fraction = usable_fraction_for_segment(segment)
    roof_sqft = float(context.get("roof_area_sqft") or 0)
    roof_capacity_kw = (roof_sqft * usable_fraction) / config.sqft_per_kw

    # Bills -> consumption
    bills = context.get("bills") or []
    avg_bill = sum(bills) / len(bills) if bills else 0.0
    monthly_kwh = (avg_bill / tariff) if tariff > 0 else 0.0
    annual_kwh = monthly_kwh * 12
    context["monthly_consumption_kwh"] = round(monthly_kwh, 1)

    sizing = recommend_capacity_kw(
        segment=segment,
        annual_consumption_kwh=annual_kwh,
        roof_capacity_kw=roof_capacity_kw,
        sanctioned_load_kw=context.get("sanctioned_load_kw"),
        specific_yield_kwh_per_kw=specific_yield,
        assumptions=config.assumptions,
    )
    capacity_kw = sizing["recommended_capacity_kw"]
    context["capacity_kw"] = capacity_kw
    context["sizing"] = sizing

    # ---- screening, cheapest checks first ----
    min_consumption = (
        config.min_monthly_consumption_kwh_residential if segment == "residential"
        else config.min_monthly_consumption_kwh_ci
    )

    if monthly_kwh < min_consumption:
        return _drop(session, "low_consumption", ack, context)
    if roof_capacity_kw < config.min_capacity_kw:
        return _drop(session, "tiny_roof", ack, context)
    if shading_loss > 35:
        return _drop(session, "heavy_shading", ack, context)
    if capacity_kw < config.min_capacity_kw:
        return _drop(session, "tiny_roof", ack, context)

    annual_generation = capacity_kw * specific_yield * (1 - shading_loss / 100.0)

    offer = build_offer(
        segment=segment,
        capacity_kw=capacity_kw,
        annual_generation_kwh=annual_generation,
        annual_consumption_kwh=annual_kwh,
        tariff_rs_kwh=tariff,
        state=site.get("state"),
        sanctioned_load_kw=context.get("sanctioned_load_kw"),
        is_manufacturing=(segment == "industrial"),
        assumptions=config.assumptions,
    )
    capex = offer["capex_option"]

    if capex["payback_years"] > config.max_payback_years:
        return _drop(session, "poor_economics", ack, context)

    best_net_monthly = capex["net_monthly_benefit_rs"]
    if "opex_option" in offer:
        best_net_monthly = max(
            best_net_monthly, offer["opex_option"]["net_monthly_benefit_rs"]
        )
    if config.require_positive_net_monthly and best_net_monthly <= 0:
        return _drop(session, "emi_exceeds_savings", ack, context)

    # ---- survivor: persist the lead and present the offer ----
    lead_id = session.get("lead_id") or f"WA-{uuid.uuid4().hex[:10].upper()}"
    session["lead_id"] = lead_id
    context["offer"] = offer

    store.upsert_lead({
        "lead_id": lead_id,
        "phone": session["phone"],
        "pincode": context.get("pincode"),
        "latitude": context.get("latitude"),
        "longitude": context.get("longitude"),
        "location_source": context.get("estimator_source"),
        "discom": context.get("discom"),
        "segment": segment,
        "status": "qualified",
        "source": "whatsapp_conversational",
        "language": language,
        "capacity_kw": capacity_kw,
        "monthly_consumption_kwh": context["monthly_consumption_kwh"],
        "tariff_rs_kwh": tariff,
        "payback_years": capex["payback_years"],
        "irr_pct": capex["irr_pct"],
        "net_monthly_benefit_rs": capex["net_monthly_benefit_rs"],
        "annual_shading_loss_pct": shading_loss,
        "usable_roof_area_m2": round(roof_sqft * usable_fraction * 0.0929, 1),
        "qualification": {
            "owned_roof": context.get("owned_roof"),
            "sanctioned_load_kw": context.get("sanctioned_load_kw"),
            "bill_count": context.get("bill_count", 0),
            "roof_photo_uploaded": context.get("roof_photo_uploaded", False),
            "roof_photo_url": context.get("roof_photo_url"),
            "gst_registered": context.get("gst_registered"),
            "business_vintage_years": context.get("business_vintage_years"),
        },
        "offer": offer,
    })
    store.record_event("qualified", lead_id=lead_id, phone=session["phone"],
                       payload={"capacity_kw": capacity_kw,
                                "net_monthly_benefit_rs":
                                    capex["net_monthly_benefit_rs"]})

    offer_text = _render_offer(language, segment, offer, tariff,
                               annual_generation, config)

    # Consent was given at the front door, so a qualified lead is routed as
    # soon as the offer is presented. No second consent question is asked.
    routing_text = _route_lead(session, context, lead_id)

    session["state"] = DONE
    session["context"] = context
    store.save_session(session)

    return _emit(session, _msg(ack, offer_text, routing_text),
                 DONE, lead_id=lead_id, terminal=True)


def _drop(session, reason_code: str, ack: str, context: dict) -> Reply:
    language = session["language"]
    session["state"] = DROPPED
    session["context"] = context
    store.save_session(session)
    store.record_event("dropped_in_conversation", phone=session["phone"],
                       payload={"reason": reason_code,
                                "capacity_kw": context.get("capacity_kw"),
                                "pincode": context.get("pincode")})
    return _emit(session, _msg(ack, t(
        language, "dropped_unviable", reason=drop_reason(language, reason_code)
    )), DROPPED, terminal=True)


def _render_offer(language, segment, offer, tariff, generation, config) -> str:
    capex = offer["capex_option"]

    if segment == "residential":
        return t(
            language, "offer_residential",
            capacity=capex["capacity_kw"],
            gross_capex=format_inr(capex["gross_capex_rs"]),
            subsidy=format_inr(capex["subsidy_rs"]),
            net_capex=format_inr(capex["net_capex_rs"]),
            emi=format_inr(capex["monthly_emi_rs"]),
            savings=format_inr(capex["monthly_savings_rs"]),
            net_benefit=format_inr(capex["net_monthly_benefit_rs"]),
            payback=capex["payback_years"],
        )

    opex = offer.get("opex_option", {})
    comparison = offer.get("comparison", {})
    ad = (capex.get("incentives") or {}).get("accelerated_depreciation") or {}

    return t(
        language, "offer_sme",
        capacity=capex["capacity_kw"],
        generation=format_inr(generation),
        gross_capex=format_inr(capex["gross_capex_rs"]),
        emi=format_inr(capex["monthly_emi_rs"]),
        savings=format_inr(capex["monthly_savings_rs"]),
        net_benefit=format_inr(capex["net_monthly_benefit_rs"]),
        tax_shield=format_inr(ad.get("year1_tax_shield_rs", 0)),
        irr=capex["irr_pct"],
        payback=capex["payback_years"],
        ppa_tariff=opex.get("ppa_tariff_rs_kwh", "-"),
        grid_tariff=round(tariff, 2),
        opex_benefit=format_inr(opex.get("net_monthly_benefit_rs", 0)),
        recommendation=(
            "CAPEX" if comparison.get("recommendation") == "capex" else "OPEX / PPA"
        ),
        rationale=comparison.get("rationale", ""),
    )


_HANDLERS = {
    ASK_LANGUAGE: _h_language,
    ASK_SEGMENT: _h_segment,
    ASK_OWNERSHIP: _h_ownership,
    ASK_PINCODE: _h_pincode,
    ASK_ROOF_AREA: _h_roof_area,
    ASK_SANCTIONED_LOAD: _h_sanctioned_load,
    ASK_BILLS: _h_bills,
    ASK_GST: _h_gst,
    ASK_VINTAGE: _h_vintage,
    ASK_PHOTO: _h_photo,
    ASK_CONSENT: _h_consent,
}
