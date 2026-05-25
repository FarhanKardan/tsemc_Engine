import unittest
import os
import sys

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram_handler.telegram_sender import TelegramSender

class TestTelegramSender(unittest.TestCase):
    def setUp(self):
        self.sender = TelegramSender()
        self.log_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "logs",
            "arb_opportunities",
        )

    def test_send_hello(self):
        """Test sending a simple hello message."""
        result = self.sender.send_message("Test message from unit test: Hello Farhan")
        self.assertTrue(result)

    def test_send_opportunity_from_log(self):
        """Test reading the last arb JSONL log and sending it."""
        if not os.path.isdir(self.log_dir):
            self.skipTest(f"Log directory not found at {self.log_dir}")

        jsonl_files = sorted(
            f for f in os.listdir(self.log_dir) if f.endswith(".jsonl")
        )
        if not jsonl_files:
            self.skipTest("No arb opportunity JSONL logs found")

        last_row = None
        try:
            import json

            path = os.path.join(self.log_dir, jsonl_files[-1])
            with open(path, "r", encoding="utf-8") as f:
                last_row = json.loads(f.readline().strip())
        except Exception as e:
            self.fail(f"Failed to read log file: {e}")

        if last_row:
            print(
                f"Sending message for opportunity: {last_row.get('Symbol')} "
                f"at {last_row.get('Timestamp')}"
            )
            formatted_message = self.sender.format_opportunity_message(last_row)
            result = self.sender.send_message(formatted_message)
            self.assertTrue(result)
        else:
            print("No data found in log file to send.")

if __name__ == '__main__':
    unittest.main()
