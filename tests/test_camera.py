"""Tests for the camera foundation."""

import unittest

from modules.camera import Camera


class CameraTests(unittest.TestCase):
    def test_release_before_open_is_safe(self):
        camera = Camera()
        camera.release()
        self.assertIsNone(camera.capture)

    def test_read_before_open_returns_none(self):
        camera = Camera()
        self.assertIsNone(camera.read())


if __name__ == "__main__":
    unittest.main()
