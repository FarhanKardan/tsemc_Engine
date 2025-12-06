import unittest
import os
import csv
import sys

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram_handler.telegram_sender import TelegramSender

class TestTelegramSender(unittest.TestCase):
    def setUp(self):
        self.sender = TelegramSender()
        self.log_file_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs', 'long_box_opportunities.csv')

    def test_send_hello(self):
        """Test sending a simple hello message."""
        result = self.sender.send_message("Test message from unit test: Hello Farhan")
        self.assertTrue(result)

    def test_send_opportunity_from_log(self):
        """Test reading the last line from log and sending it."""
        if not os.path.exists(self.log_file_path):
            self.skipTest(f"Log file not found at {self.log_file_path}")

        last_row = None
        try:
            with open(self.log_file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                # Iterate to get the last row
                for row in reader:
                    last_row = row
        except Exception as e:
            self.fail(f"Failed to read log file: {e}")

        if last_row:
            print(f"Sending message for opportunity: {last_row.get('Symbol')} at {last_row.get('Timestamp')}")
            formatted_message = self.sender.format_opportunity_message(last_row)
            result = self.sender.send_message(formatted_message)
            self.assertTrue(result)
        else:
            print("No data found in log file to send.")

if __name__ == '__main__':
    unittest.main()
