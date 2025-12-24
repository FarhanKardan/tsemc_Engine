import aiohttp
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

    def _money_bags_for_profit_percent(self, profit_percent: float) -> str:
        """
        Returns 💰 repeated based on profit percent thresholds:
        - < 3%: none
        - 3% to <5%: 💰
        - 5% to <10%: 💰💰
        - 10% to <15%: 💰💰💰
        - >= 15%: 💰💰💰💰
        """
        if profit_percent < 3:
            return ""
        if profit_percent < 5:
            return "💰"
        if profit_percent < 10:
            return "💰💰"
        if profit_percent < 15:
            return "💰💰💰"
        return "💰💰💰💰"

    def _safe_float(self, val: Any, default: float = 0.0) -> float:
        """Best-effort conversion to float (handles '12.3%' strings too)."""
        try:
            return float(val)
        except Exception:
            pass
        try:
            s = str(val).strip().replace(",", "")
            if s.endswith("%"):
                s = s[:-1]
            return float(s)
        except Exception:
            return default

    async def send_message(self, text: str) -> bool:
        """Sends a text message to the configured Telegram API endpoint asynchronously."""
        params = {"text": text}
        try:
            logger.info(f"Sending telegram message: {text[:50]}...")
            async with aiohttp.ClientSession() as session:
                async with session.get(self.api_url, params=params, timeout=10) as response:
                    
                    # Read response text
                    try:
                        data = await response.json()
                        if isinstance(data, dict) and data.get("message") == "telegram send failed":
                            logger.error(f"Failed to send telegram message (API Error): {data}")
                            return False
                    except Exception:
                        pass # Response might not be JSON, proceed with status code check

                    if response.status == 200:
                        logger.info("Message sent successfully.")
                        return True
                    else:
                        body = await response.text()
                        logger.error(f"Failed to send telegram message. Status: {response.status}, Body: {body}")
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
        profit_percent_value = self._safe_float(opportunity.get("Profit_Percent", 0), default=0.0)
        profit_percent = esc(f"{profit_percent_value:.2f}%")
        cost = esc(opportunity.get("Cost", "0"))
        expiry = esc(opportunity.get("Expiry", "Unknown"))
        strike_low = esc(opportunity.get("Strike_Low", ""))
        strike_high = esc(opportunity.get("Strike_High", ""))
        max_contracts = esc(opportunity.get("Max_Contracts", ""))
        timestamp = esc(opportunity.get("Timestamp", ""))
        
        # New detailed fields
        bc_price = esc(opportunity.get("Buy_Call_Price", 0))
        bc_vol = esc(opportunity.get("Buy_Call_Vol", 0))
        bp_price = esc(opportunity.get("Buy_Put_Price", 0))
        bp_vol = esc(opportunity.get("Buy_Put_Vol", 0))
        sc_price = esc(opportunity.get("Sell_Call_Price", 0))
        sc_vol = esc(opportunity.get("Sell_Call_Vol", 0))
        sp_price = esc(opportunity.get("Sell_Put_Price", 0))
        sp_vol = esc(opportunity.get("Sell_Put_Vol", 0))

        money_bags = self._money_bags_for_profit_percent(profit_percent_value)
        title = "*New Arbitrage Opportunity*"
        if money_bags:
            title = f"{money_bags} {title} {money_bags}"

        # We keep the bold markers * * around the title, but escape the hyphen in the range.
        message = (
            f"{title}\n\n"
            f"📅 Time: {timestamp}\n"
            f"🔠 Symbol: {symbol}\n"
            f"⏳ Expiry: {expiry}\n"
            f"📉 Strike Range: {strike_low} \\- {strike_high}\n"
            f"💵 Profit: {profit} \\({profit_percent}\\)\n"
            f"💸 Cost: {cost}\n"
            f"🔢 Max Contracts: {max_contracts}\n\n"
            
            f"🔵 *Buy Legs:*\n"
            f"Call: {bc_price} \\(Vol: {bc_vol}\\)\n"
            f"Put: {bp_price} \\(Vol: {bp_vol}\\)\n\n"
            
            f"🔴 *Sell Legs:*\n"
            f"Call: {sc_price} \\(Vol: {sc_vol}\\)\n"
            f"Put: {sp_price} \\(Vol: {sp_vol}\\)"
        )
        return message
