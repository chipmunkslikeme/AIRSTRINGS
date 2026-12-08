"""Tests for confirmed keyboard and mouse clear controls."""

import unittest
from unittest.mock import Mock

import cv2
import numpy as np

from modules.clear_control import ClearAllController


class ClearAllControllerTests(unittest.TestCase):
    def setUp(self):
        self.clear_strings = Mock()
        self.controller = ClearAllController(self.clear_strings)

    def test_keyboard_requires_confirmation_and_supports_cancel(self):
        self.assertFalse(self.controller.handle_key(ord("c"), now=0.0))
        self.assertFalse(self.controller.handle_key(ord("n"), now=0.1))
        self.clear_strings.assert_not_called()

        self.controller.handle_key(ord("c"), now=1.0)
        self.assertTrue(self.controller.handle_key(ord("y"), now=1.1))
        self.clear_strings.assert_called_once_with()

    def test_second_c_confirms_clear(self):
        self.controller.handle_key(ord("c"), now=0.0)

        self.assertTrue(self.controller.handle_key(ord("c"), now=0.1))
        self.clear_strings.assert_called_once_with()

    def test_confirmation_expires(self):
        self.controller.handle_key(ord("c"), now=0.0)

        self.assertFalse(self.controller.handle_key(ord("y"), now=6.0))
        self.clear_strings.assert_not_called()

    def test_button_is_visible_and_requires_a_second_click(self):
        frame = np.zeros((400, 640, 3), dtype=np.uint8)
        self.controller.draw(frame, now=0.0)
        bounds = self.controller._button_bounds
        self.assertIsNotNone(bounds)
        left, top, right, bottom = bounds
        click_x = (left + right) // 2
        click_y = (top + bottom) // 2

        self.controller.handle_mouse(cv2.EVENT_LBUTTONDOWN, click_x, click_y)
        self.clear_strings.assert_not_called()
        self.controller.handle_mouse(cv2.EVENT_LBUTTONDOWN, click_x, click_y)

        self.clear_strings.assert_called_once_with()

    def test_click_outside_button_does_nothing(self):
        self.controller.draw(np.zeros((400, 640, 3), dtype=np.uint8), now=0.0)

        self.controller.handle_mouse(cv2.EVENT_LBUTTONDOWN, 500, 100)

        self.clear_strings.assert_not_called()


if __name__ == "__main__":
    unittest.main()
