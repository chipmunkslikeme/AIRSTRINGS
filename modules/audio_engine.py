"""Asynchronous synthesized-string playback using the pygame-ce mixer."""

import math
import queue
import threading

import numpy as np
import pygame


DEFAULT_SAMPLE_RATE = 22050
DEFAULT_DURATION_SECONDS = 0.9
DEFAULT_MIXER_BUFFER = 512
DEFAULT_AUDIO_CHANNELS = 2
DEFAULT_CHANNEL_COUNT = 32
DEFAULT_MASTER_VOLUME = 0.7
HARMONIC_COUNT = 12

Point = tuple[float, float]
_PluckRequest = tuple[int, float] | None


def normalized_position_along_string(
    crossing_position: Point,
    string_start: Point,
    string_end: Point,
    frame_width: int,
    frame_height: int,
) -> float | None:
    """Project a pixel crossing onto a string and return a value from 0 to 1.

    String endpoints are normalized frame coordinates; the crossing is in
    pixels, as provided by PluckEvent. Degenerate strings have no position.
    """
    if frame_width <= 0 or frame_height <= 0:
        raise ValueError("Frame dimensions must be positive.")
    if not all(
        math.isfinite(value)
        for point in (crossing_position, string_start, string_end)
        for value in point
    ):
        raise ValueError("String and crossing coordinates must be finite.")

    start_x, start_y = string_start[0] * frame_width, string_start[1] * frame_height
    end_x, end_y = string_end[0] * frame_width, string_end[1] * frame_height
    segment_x, segment_y = end_x - start_x, end_y - start_y
    length_squared = segment_x * segment_x + segment_y * segment_y
    if length_squared == 0:
        return None

    offset_x = crossing_position[0] - start_x
    offset_y = crossing_position[1] - start_y
    fraction = (offset_x * segment_x + offset_y * segment_y) / length_squared
    return min(max(fraction, 0.0), 1.0)


def synthesize_string(
    midi_note: int,
    position: float,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    duration_seconds: float = DEFAULT_DURATION_SECONDS,
    audio_channels: int = DEFAULT_AUDIO_CHANNELS,
) -> np.ndarray:
    """Generate signed 16-bit PCM shaped for a mono or stereo mixer."""
    if (
        isinstance(midi_note, bool)
        or not isinstance(midi_note, int)
        or not 0 <= midi_note <= 127
    ):
        raise ValueError("midi_note must be between 0 and 127.")
    if not math.isfinite(position) or not 0.0 <= position <= 1.0:
        raise ValueError("position must be between 0 and 1.")
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive.")
    if not math.isfinite(duration_seconds) or duration_seconds <= 0:
        raise ValueError("duration_seconds must be finite and positive.")
    if audio_channels not in (1, 2):
        raise ValueError("audio_channels must be 1 (mono) or 2 (stereo).")

    # Position changes harmonic balance only; the fundamental stays on pitch.
    frequency = 440.0 * 2.0 ** ((midi_note - 69) / 12.0)
    sample_count = max(1, round(sample_rate * duration_seconds))
    times = np.arange(sample_count, dtype=np.float64) / sample_rate
    waveform = np.zeros(sample_count, dtype=np.float64)
    clamped_position = min(max(position, 0.03), 0.97)
    position_scale = math.sin(math.pi * clamped_position)
    available_harmonics = min(
        HARMONIC_COUNT,
        max(1, int((sample_rate / 2) / frequency)),
    )

    for harmonic in range(1, available_harmonics + 1):
        strength = (
            math.sin(math.pi * harmonic * clamped_position)
            / (harmonic**2 * position_scale)
        )
        partial_decay = np.exp(-times * (0.15 * harmonic))
        waveform += strength * np.sin(
            2.0 * math.pi * frequency * harmonic * times
        ) * partial_decay

    peak = float(np.max(np.abs(waveform)))
    if peak > 0:
        waveform /= peak
    attack = (1.0 - np.exp(-times / 0.006)) ** 1.2
    decay = np.exp(-1.7 * times)
    mono_pcm = np.clip(waveform * attack * decay * 28000, -32768, 32767)
    mono_pcm = mono_pcm.astype(np.int16)
    if audio_channels == 1:
        return mono_pcm
    return np.repeat(mono_pcm[:, np.newaxis], audio_channels, axis=1)


class AudioEngine:
    """Queue synthesized notes for playback without blocking the camera loop."""

    def __init__(
        self,
        *,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        duration_seconds: float = DEFAULT_DURATION_SECONDS,
        buffer_size: int = DEFAULT_MIXER_BUFFER,
        channel_count: int = DEFAULT_CHANNEL_COUNT,
        master_volume: float = DEFAULT_MASTER_VOLUME,
    ) -> None:
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive.")
        if not math.isfinite(duration_seconds) or duration_seconds <= 0:
            raise ValueError("duration_seconds must be finite and positive.")
        if buffer_size <= 0 or channel_count <= 0:
            raise ValueError("buffer_size and channel_count must be positive.")
        self._validate_volume(master_volume)

        self.sample_rate = sample_rate
        self.duration_seconds = duration_seconds
        self.buffer_size = buffer_size
        self.channel_count = channel_count
        self._master_volume = master_volume
        self._muted = False
        self._available = False
        self._initialized = False
        self._owns_mixer = False
        self._audio_channels = DEFAULT_AUDIO_CHANNELS
        self._error: str | None = None
        self._requests: queue.Queue[_PluckRequest] = queue.Queue()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._voice_lock = threading.Lock()
        self._active_voices: list[
            tuple[pygame.mixer.Channel, pygame.mixer.Sound]
        ] = []

    @property
    def available(self) -> bool:
        return self._available

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def master_volume(self) -> float:
        return self._master_volume

    @property
    def muted(self) -> bool:
        return self._muted

    def initialize(self) -> bool:
        """Initialize the mixer and playback worker, or report unavailable."""
        if self._initialized:
            return self._available

        self._requests = queue.Queue()
        self._stop_event.clear()
        self._owns_mixer = pygame.mixer.get_init() is None
        try:
            if self._owns_mixer:
                pygame.mixer.init(
                    frequency=self.sample_rate,
                    size=-16,
                    channels=DEFAULT_AUDIO_CHANNELS,
                    buffer=self.buffer_size,
                )
            mixer_configuration = pygame.mixer.get_init()
            if mixer_configuration is None:
                raise pygame.error("The pygame mixer did not initialize.")
            actual_sample_rate, sample_format, audio_channels = mixer_configuration
            if sample_format != -16:
                raise pygame.error(
                    "AIRSTRINGS requires a signed 16-bit pygame mixer."
                )
            if audio_channels not in (1, 2):
                raise pygame.error(
                    f"Unsupported pygame mixer channel count: {audio_channels}."
                )
            self.sample_rate = actual_sample_rate
            self._audio_channels = audio_channels
            pygame.mixer.set_num_channels(self.channel_count)
        except (pygame.error, OSError) as exc:
            self._error = str(exc)
            self._available = False
            if self._owns_mixer:
                pygame.mixer.quit()
                self._owns_mixer = False
            self._initialized = True
            return False

        self._error = None
        self._available = True
        self._initialized = True
        self._worker = threading.Thread(
            target=self._playback_worker,
            name="AIRSTRINGS-audio",
            daemon=True,
        )
        self._worker.start()
        return True

    def play_note(self, midi_note: int, position: float) -> bool:
        """Queue a note; return immediately without generating audio here."""
        if (
            isinstance(midi_note, bool)
            or not isinstance(midi_note, int)
            or not 0 <= midi_note <= 127
        ):
            raise ValueError("midi_note must be between 0 and 127.")
        if not math.isfinite(position) or not 0.0 <= position <= 1.0:
            raise ValueError("position must be between 0 and 1.")
        with self._voice_lock:
            if not self._available or self._stop_event.is_set():
                return False
            self._requests.put_nowait((midi_note, position))
            return True

    def set_master_volume(self, volume: float) -> None:
        """Set output volume from silence (0.0) to full volume (1.0)."""
        self._validate_volume(volume)
        with self._voice_lock:
            self._master_volume = volume
            effective_volume = self._effective_volume()
            self._update_active_voice_volumes(effective_volume)

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute both current voices and future notes."""
        with self._voice_lock:
            self._muted = bool(muted)
            self._update_active_voice_volumes(self._effective_volume())

    def toggle_mute(self) -> bool:
        """Toggle mute and return the new mute state."""
        with self._voice_lock:
            self._muted = not self._muted
            self._update_active_voice_volumes(self._effective_volume())
            return self._muted

    def close(self) -> None:
        """Stop the worker and release the mixer if this engine initialized it."""
        with self._voice_lock:
            self._stop_event.set()
            self._available = False
            worker = self._worker
            if worker is not None:
                self._requests.put_nowait(None)
        if worker is not None:
            worker.join()
            self._worker = None

        with self._voice_lock:
            for channel, _ in self._active_voices:
                channel.stop()
            self._active_voices.clear()

        if self._owns_mixer:
            pygame.mixer.quit()
            self._owns_mixer = False
        self._available = False
        self._initialized = False

    def _playback_worker(self) -> None:
        while not self._stop_event.is_set():
            request = self._requests.get()
            if request is None:
                return

            midi_note, position = request
            try:
                samples = synthesize_string(
                    midi_note,
                    position,
                    self.sample_rate,
                    self.duration_seconds,
                    self._audio_channels,
                )
                if self._stop_event.is_set():
                    return
                sound = pygame.sndarray.make_sound(samples)
                self._play_sound(sound)
            except (pygame.error, ValueError) as exc:
                with self._voice_lock:
                    self._error = str(exc)
                    self._available = False
                    error = self._error
                print(f"WARNING: Audio playback stopped: {error}")
                return

    def _play_sound(self, sound: pygame.mixer.Sound) -> None:
        with self._voice_lock:
            self._active_voices = [
                (channel, active_sound)
                for channel, active_sound in self._active_voices
                if channel.get_busy()
            ]
            effective_volume = self._effective_volume()
            sound.set_volume(effective_volume)
            channel = sound.play()
            if channel is None:
                print(
                    "WARNING: No free audio channel; this pluck was not played."
                )
                return
            channel.set_volume(effective_volume)
            self._active_voices.append((channel, sound))

    def _effective_volume(self) -> float:
        return 0.0 if self._muted else self._master_volume

    def _update_active_voice_volumes(self, volume: float) -> None:
        self._active_voices = [
            (channel, sound)
            for channel, sound in self._active_voices
            if channel.get_busy()
        ]
        for channel, _ in self._active_voices:
            channel.set_volume(volume)

    @staticmethod
    def _validate_volume(volume: float) -> None:
        if not math.isfinite(volume) or not 0.0 <= volume <= 1.0:
            raise ValueError("volume must be between 0 and 1.")
