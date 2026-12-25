import unittest
from unittest.mock import patch
from PIL import Image  # Import PIL.Image
import os
import sys
import tempfile
# Ensure the path to the directory containing pdf_converter.py is added to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

# Assuming your pdf_converter.py is in the same directory
import pdf_converter  # Replace with the actual name of your module

class TestConvertPdfToImages(unittest.TestCase):

    def test_convert_pdf_to_images_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = os.path.join(tmp, "blank.pdf")
            Image.new("RGB", (100, 100), "white").save(pdf_path)

            with patch.object(pdf_converter, "UPLOAD_DIR", tmp):
                output = pdf_converter.convert_pdf_to_images(pdf_path, "user")

            self.assertTrue(os.path.isfile(output))

if __name__ == '__main__':
    unittest.main()