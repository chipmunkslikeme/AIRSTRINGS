"""Assign stable C Major pitches to AIRSTRINGS string IDs."""


C_MAJOR_INTERVALS = (0, 2, 4, 5, 7, 9, 11)
FIRST_MIDI_NOTE = 60  # C4
OCTAVES_PER_CYCLE = 2
NOTES_PER_CYCLE = len(C_MAJOR_INTERVALS) * OCTAVES_PER_CYCLE + 1
NOTE_NAMES = (
    "C",
    "C#",
    "D",
    "D#",
    "E",
    "F",
    "F#",
    "G",
    "G#",
    "A",
    "A#",
    "B",
)


def note_for_string_id(string_id: int) -> int:
    """Return a stable C Major MIDI note for a positive string ID.

    Notes rise from C4 through C6, then repeat from C4. The fixed mapping
    means deleting a string never changes the pitches assigned to other strings.
    """
    if (
        isinstance(string_id, bool)
        or not isinstance(string_id, int)
        or string_id < 1
    ):
        raise ValueError("string_id must be a positive integer.")

    note_index = (string_id - 1) % NOTES_PER_CYCLE
    if note_index == NOTES_PER_CYCLE - 1:
        return FIRST_MIDI_NOTE + 24
    octave = note_index // len(C_MAJOR_INTERVALS)
    scale_degree = note_index % len(C_MAJOR_INTERVALS)
    return FIRST_MIDI_NOTE + octave * 12 + C_MAJOR_INTERVALS[scale_degree]


def note_name(midi_note: int) -> str:
    """Return a readable note name such as C4 or A#5."""
    if (
        isinstance(midi_note, bool)
        or not isinstance(midi_note, int)
        or not 0 <= midi_note <= 127
    ):
        raise ValueError("midi_note must be between 0 and 127.")
    return f"{NOTE_NAMES[midi_note % 12]}{midi_note // 12 - 1}"
