"""Tests for the camera foundation."""

import unittest
from unittest.mock import Mock, patch

import cv2

from config import CAMERA_FPS
from modules.camera import Camera


class CameraTests(unittest.TestCase):
    def test_custom_resolution_is_retained(self):
        camera = Camera(width=1920, height=1080)

        self.assertEqual(camera.width, 1920)
        self.assertEqual(camera.height, 1080)

    def test_invalid_resolution_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be positive"):
            Camera(width=0, height=720)

    def test_open_requests_the_configured_resolution(self):
        capture = Mock()
        capture.isOpened.return_value = True
        with patch("modules.camera.cv2.VideoCapture", return_value=capture):
            camera = Camera(width=1920, height=1080)
            self.assertTrue(camera.open())

        capture.set.assert_any_call(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        capture.set.assert_any_call(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        capture.set.assert_any_call(cv2.CAP_PROP_FPS, CAMERA_FPS)
        camera.release()

    def test_release_before_open_is_safe(self):
        camera = Camera()
        camera.release()
        self.assertIsNone(camera.capture)

    def test_read_before_open_returns_none(self):
        camera = Camera()
        self.assertIsNone(camera.read())


if __name__ == "__main__":
    unittest.main()
