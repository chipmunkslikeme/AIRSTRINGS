"""Tests for string synthesis, pluck positions, and asynchronous audio control."""

import queue
import time
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame

from modules.audio_engine import (
    AudioEngine,
    DEFAULT_AUDIO_CHANNELS,
    normalized_position_along_string,
    synthesize_string,
)


class AudioEngineTests(unittest.TestCase):
    def test_synthesis_returns_audible_pcm_and_position_changes_the_sound(self):
        center = synthesize_string(60, 0.5, sample_rate=8000, duration_seconds=0.1)
        off_center = synthesize_string(
            60,
            0.2,
            sample_rate=8000,
            duration_seconds=0.1,
        )

        self.assertEqual(center.dtype, np.int16)
        self.assertEqual(center.shape, (800, 2))
        self.assertGreater(np.max(np.abs(center)), 0)
        self.assertFalse(np.array_equal(center, off_center))
        np.testing.assert_array_equal(center[:, 0], center[:, 1])

    def test_synthesis_can_match_an_existing_mono_mixer(self):
        samples = synthesize_string(
            60,
            0.5,
            sample_rate=8000,
            duration_seconds=0.1,
            audio_channels=1,
        )

        self.assertEqual(samples.dtype, np.int16)
        self.assertEqual(samples.shape, (800,))

    def test_fundamental_pitch_is_stable_across_plucking_positions(self):
        samples = [
            synthesize_string(
                69,
                position,
                sample_rate=22050,
                duration_seconds=0.5,
            )[:, 0]
            for position in (0.2, 0.5, 0.8)
        ]
        peak_bins = [
            int(np.argmax(np.abs(np.fft.rfft(sample.astype(np.float64)))[1:]) + 1)
            for sample in samples
        ]

        self.assertEqual(peak_bins, [peak_bins[0]] * len(peak_bins))

    def test_invalid_note_and_position_are_rejected(self):
        for note, position in ((-1, 0.5), (128, 0.5), (60, -0.1), (60, 1.1)):
            with self.subTest(note=note, position=position):
                with self.assertRaises(ValueError):
                    synthesize_string(note, position)

    def test_crossing_position_is_projected_onto_string(self):
        fraction = normalized_position_along_string(
            (50, 50),
            (0.1, 0.1),
            (0.9, 0.9),
            100,
            100,
        )
        self.assertAlmostEqual(fraction, 0.5)

    def test_crossing_projection_clamps_to_string_endpoints(self):
        fraction = normalized_position_along_string(
            (150, 150),
            (0.1, 0.1),
            (0.9, 0.9),
            100,
            100,
        )
        self.assertEqual(fraction, 1.0)

    def test_zero_length_string_has_no_playable_position(self):
        self.assertIsNone(
            normalized_position_along_string(
                (50, 50),
                (0.5, 0.5),
                (0.5, 0.5),
                100,
                100,
            )
        )

    def test_device_initialization_failure_is_reported_without_raising(self):
        engine = AudioEngine()
        with (
            patch("modules.audio_engine.pygame.mixer.get_init", return_value=None),
            patch(
                "modules.audio_engine.pygame.mixer.init",
                side_effect=pygame.error("device unavailable"),
            ),
            patch("modules.audio_engine.pygame.mixer.quit") as mixer_quit,
        ):
            self.assertFalse(engine.initialize())
            self.assertFalse(engine.available)
            self.assertIn("device unavailable", engine.error)
            self.assertFalse(engine.play_note(60, 0.5))
            engine.close()

        mixer_quit.assert_called_once()

    def test_overlapping_voices_play_and_volume_and_mute_apply(self):
        engine = AudioEngine(sample_rate=8000, duration_seconds=0.05)
        played_sounds: queue.Queue[Mock] = queue.Queue()
        channels: list[Mock] = []

        def make_sound(samples):
            self.assertEqual(samples.dtype, np.int16)
            self.assertEqual(samples.shape, (400, 2))
            sound = Mock()
            channel = Mock()
            channel.get_busy.return_value = True
            sound.play.return_value = channel
            channels.append(channel)
            played_sounds.put(sound)
            return sound

        with (
            patch(
                "modules.audio_engine.pygame.mixer.get_init",
                side_effect=(None, (8000, -16, 2)),
            ),
            patch("modules.audio_engine.pygame.mixer.init") as mixer_init,
            patch("modules.audio_engine.pygame.mixer.set_num_channels"),
            patch("modules.audio_engine.pygame.mixer.quit") as mixer_quit,
            patch(
                "modules.audio_engine.pygame.sndarray.make_sound",
                side_effect=make_sound,
            ),
        ):
            self.assertTrue(engine.initialize())
            mixer_init.assert_called_once_with(
                frequency=8000,
                size=-16,
                channels=DEFAULT_AUDIO_CHANNELS,
                buffer=512,
            )
            engine.set_master_volume(0.35)
            self.assertTrue(engine.play_note(60, 0.25))
            self.assertTrue(engine.play_note(64, 0.75))

            first = played_sounds.get(timeout=2)
            second = played_sounds.get(timeout=2)
            self.assertEqual(first.play.call_count, 1)
            self.assertEqual(second.play.call_count, 1)

            deadline = time.monotonic() + 2
            while len(engine._active_voices) < 2 and time.monotonic() < deadline:
                time.sleep(0.005)
            self.assertEqual(len(engine._active_voices), 2)

            engine.set_muted(True)
            self.assertTrue(engine.muted)
            for channel in channels:
                self.assertEqual(channel.set_volume.call_args.args[0], 0.0)

            engine.set_muted(False)
            self.assertFalse(engine.muted)
            for channel in channels:
                self.assertEqual(channel.set_volume.call_args.args[0], 0.35)

            engine.close()

        mixer_quit.assert_called_once()
        self.assertFalse(engine.available)

    def test_stereo_array_conversion_error_is_reported_without_worker_crash(self):
        engine = AudioEngine(sample_rate=8000, duration_seconds=0.05)
        with (
            patch(
                "modules.audio_engine.pygame.mixer.get_init",
                side_effect=(None, (8000, -16, 2)),
            ),
            patch("modules.audio_engine.pygame.mixer.init"),
            patch("modules.audio_engine.pygame.mixer.set_num_channels"),
            patch("modules.audio_engine.pygame.mixer.quit"),
            patch(
                "modules.audio_engine.pygame.sndarray.make_sound",
                side_effect=ValueError(
                    "Array must be 2-dimensional for stereo mixer"
                ),
            ),
        ):
            self.assertTrue(engine.initialize())
            self.assertTrue(engine.play_note(60, 0.5))

            deadline = time.monotonic() + 2
            while engine.available and time.monotonic() < deadline:
                time.sleep(0.005)

            self.assertFalse(engine.available)
            self.assertIn("2-dimensional", engine.error)
            self.assertIsNotNone(engine._worker)
            self.assertFalse(engine._worker.is_alive())
            engine.close()

    def test_volume_is_bounded(self):
        engine = AudioEngine()
        for volume in (-0.1, 1.1):
            with self.subTest(volume=volume):
                with self.assertRaises(ValueError):
                    engine.set_master_volume(volume)


if __name__ == "__main__":
    unittest.main()
