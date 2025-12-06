import requests
import logging
import json
import re
from typing import Dict, Any

logger = logging.getLogger(__name__)

class TelegramSender:
    def __init__(self, api_url: str = "https://premium.rb.hostkhaneh.xyz/api/tsetmc/"):
        self.api_url = api_url

    def _escape_markdown_v2(self, text: str) -> str:
        """
        Escapes characters reserved in Telegram MarkdownV2.
        Reserved chars: _ * [ ] ( ) ~ ` > # + - = | { } . !
        """
        reserved_chars = r"([_*\[\]()~`>#+\-=|{}.!])"
        return re.sub(reserved_chars, r"\\\1", str(text))

    def send_message(self, text: str) -> bool:
        """Sends a text message to the configured Telegram API endpoint."""
        params = {"text": text}
        try:
            logger.info(f"Sending telegram message: {text[:50]}...")
            response = requests.get(self.api_url, params=params, timeout=10)
            
            # Check for API-specific error even if status is 200
            try:
                data = response.json()
                if isinstance(data, dict) and data.get("message") == "telegram send failed":
                    logger.error(f"Failed to send telegram message (API Error): {data}")
                    return False
            except json.JSONDecodeError:
                pass # Response might not be JSON, proceed with status code check

            if response.status_code == 200:
                logger.info("Message sent successfully.")
                return True
            else:
                logger.error(f"Failed to send telegram message. Status: {response.status_code}, Body: {response.text}")
                return False
        except Exception as e:
            logger.error(f"Error sending telegram message: {e}")
            return False

    def format_opportunity_message(self, opportunity: Dict[str, Any]) -> str:
        """Formats an arbitrage opportunity dictionary into a readable message."""
        
        # Helper to escape fields
        def esc(val):
            return self._escape_markdown_v2(val)

        symbol = esc(opportunity.get("Symbol", "Unknown"))
        profit = esc(opportunity.get("Profit", "0"))
        cost = esc(opportunity.get("Cost", "0"))
        expiry = esc(opportunity.get("Expiry", "Unknown"))
        strike_low = esc(opportunity.get("Strike_Low", ""))
        strike_high = esc(opportunity.get("Strike_High", ""))
        max_contracts = esc(opportunity.get("Max_Contracts", ""))
        details = esc(opportunity.get("Details", ""))
        timestamp = esc(opportunity.get("Timestamp", ""))

        # We keep the bold markers * * around the title, but escape the hyphen in the range.
        message = (
            f"💰 *New Arbitrage Opportunity* 💰\n\n"
            f"📅 Time: {timestamp}\n"
            f"🔠 Symbol: {symbol}\n"
            f"⏳ Expiry: {expiry}\n"
            f"📉 Strike Range: {strike_low} \\- {strike_high}\n"
            f"💵 Profit: {profit}\n"
            f"💸 Cost: {cost}\n"
            f"🔢 Max Contracts: {max_contracts}\n\n"
            f"📝 Details: {details}"
        )
        return message
