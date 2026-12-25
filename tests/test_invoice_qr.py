import unittest
import base64
import os
import sys

import qrcode
# Ensure the path to the directory containing pdf_converter.py is added to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from invoice_qr import decode_qr_from_image  # Replace with your actual module

class TestQRDecoder(unittest.TestCase):

    def test_decode_qr_from_png(self):
        """Test decoding a generated QR code with invented data."""
        payload = base64.b64encode(b"\x01\x0cExample Shop").decode()
        img = qrcode.make(payload).get_image().convert("RGB")

        self.assertEqual(decode_qr_from_image(img), payload)

if __name__ == "__main__":
    unittest.main()
