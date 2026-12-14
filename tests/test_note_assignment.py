"""Tests for stable C Major note assignment."""

import unittest

from modules.note_assignment import note_for_string_id, note_name


class NoteAssignmentTests(unittest.TestCase):
    def test_string_ids_follow_c_major_from_c4_through_c6(self):
        self.assertEqual(
            [note_for_string_id(string_id) for string_id in range(1, 16)],
            [60, 62, 64, 65, 67, 69, 71, 72, 74, 76, 77, 79, 81, 83, 84],
        )
        self.assertEqual(note_name(60), "C4")
        self.assertEqual(note_name(84), "C6")

    def test_deleting_a_string_does_not_change_other_assignments(self):
        assignments = {
            string_id: note_for_string_id(string_id)
            for string_id in (1, 3, 8, 15, 16, 29)
        }
        remaining_ids = (1, 8, 15, 29)

        self.assertEqual(
            {string_id: note_for_string_id(string_id) for string_id in remaining_ids},
            {string_id: assignments[string_id] for string_id in remaining_ids},
        )

    def test_note_sequence_repeats_after_fifteen_strings(self):
        self.assertEqual(note_for_string_id(16), note_for_string_id(1))
        self.assertEqual(note_for_string_id(30), note_for_string_id(15))

    def test_non_positive_ids_are_rejected(self):
        for string_id in (0, -1):
            with self.subTest(string_id=string_id):
                with self.assertRaises(ValueError):
                    note_for_string_id(string_id)


if __name__ == "__main__":
    unittest.main()
