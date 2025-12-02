
from typing import Dict, List, Any
from datetime import datetime
import re

class DataAggregator:
    """
    Aggregates raw TSETMC overview data and groups it by:
    1. Underlying Symbol (e.g., "اهرم")
    2. Expiry Date (e.g., "1404/09/26")
    """

    def group_data(self, raw_items: List[Dict[str, Any]]) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
        """
        Returns a dictionary structure:
        {
            "Symbol_Name": {
                "Expiry_Date": [Item1, Item2, ...]
            }
        }
        """
        aggregated_data = {}

        for item in raw_items:
            # Extract Description (contains both Symbol and Expiry)
            # Try Put description first, then Call
            desc = item.get("lVal30_P") or item.get("lVal30_C")
            
            if not desc:
                continue

            # Parse Description: "اختيارف اهرم-18000-1404/09/26"
            # Format: "Type Symbol-Strike-Expiry"
            try:
                parts = desc.split("-")
                if len(parts) >= 3:
                    # Symbol part might be "اختيارف اهرم" -> split to get "اهرم"
                    # Usually the symbol is the word before the first dash
                    # Let's refine parsing.
                    
                    # Often: "اختيارف اهرم" is part 0
                    symbol_part = parts[0]
                    symbol_name = symbol_part.replace("اختيارف ", "").strip()
                    
                    # Expiry is usually the last part
                    expiry_date = parts[-1].strip()
                    
                    # Add to structure
                    if symbol_name not in aggregated_data:
                        aggregated_data[symbol_name] = {}
                    
                    if expiry_date not in aggregated_data[symbol_name]:
                        aggregated_data[symbol_name][expiry_date] = []
                    
                    aggregated_data[symbol_name][expiry_date].append(item)
            except Exception:
                # Fallback or log error
                continue
                
        return aggregated_data

    def get_option_chain(self, symbol: str, expiry: str, data: Dict) -> List[Dict[str, Any]]:
        """Helper to retrieve a specific chain list."""
        return data.get(symbol, {}).get(expiry, [])





