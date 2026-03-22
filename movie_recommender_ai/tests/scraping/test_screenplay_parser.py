"""Tests for the screenplay parser."""

import pytest
from src.scraping.screenplay_parser import (
    parse_screenplay,
    get_dialogue_blocks,
    get_action_blocks,
    BlockType,
)


SAMPLE_SCREENPLAY = """
FADE IN:

INT. CHASE HOTEL - NIGHT

The hotel was abandoned after a fire licked its way
across the polyester carpeting, destroying several rooms.

                         TRINITY
             Is everything in place?

                         CYPHER
             You weren't supposed to relieve me.

                         TRINITY
             I know, but I felt like taking a shift.

Trinity crouches by the window, watching the street below.
A police car pulls up outside. Two officers get out.

EXT. STREET - NIGHT

The officers approach the building with guns drawn.
Blood splatters across the wall as the fight erupts.

                         OFFICER
             Freeze! Don't move!

                         TRINITY
             I need an exit.

Trinity runs through the corridor, smashing through a
window. Glass shatters everywhere.

INT. BEDROOM - NIGHT

Sarah slowly undresses by the window. The moonlight
illuminates the room.

                         NEO
             I love you.
"""


class TestScreenplayParser:
    def test_parses_scene_headers(self):
        blocks = parse_screenplay(SAMPLE_SCREENPLAY)
        headers = [b for b in blocks if b.type == BlockType.SCENE_HEADER]
        assert len(headers) == 3
        assert "CHASE HOTEL" in headers[0].text
        assert "STREET" in headers[1].text
        assert "BEDROOM" in headers[2].text

    def test_parses_dialogue_blocks(self):
        blocks = parse_screenplay(SAMPLE_SCREENPLAY)
        dialogues = get_dialogue_blocks(blocks)
        assert len(dialogues) >= 5

        # Check character names
        characters = {d.character for d in dialogues}
        assert "TRINITY" in characters
        assert "CYPHER" in characters
        assert "NEO" in characters

    def test_parses_action_blocks(self):
        blocks = parse_screenplay(SAMPLE_SCREENPLAY)
        actions = get_action_blocks(blocks)
        assert len(actions) >= 3

        # Should find the violent action
        action_texts = " ".join(a.text for a in actions)
        assert "blood" in action_texts.lower() or "splatters" in action_texts.lower()

    def test_position_indices_are_sequential(self):
        blocks = parse_screenplay(SAMPLE_SCREENPLAY)
        indices = [b.position_index for b in blocks]
        for i in range(1, len(indices)):
            assert indices[i] > indices[i - 1]

    def test_dialogue_text_content(self):
        blocks = parse_screenplay(SAMPLE_SCREENPLAY)
        dialogues = get_dialogue_blocks(blocks)

        trinity_lines = [d for d in dialogues if d.character == "TRINITY"]
        assert len(trinity_lines) >= 2
        assert any("in place" in d.text.lower() for d in trinity_lines)

    def test_empty_input(self):
        blocks = parse_screenplay("")
        assert blocks == []

    def test_no_dialogue(self):
        screenplay = """
INT. WAREHOUSE - NIGHT

A dark room. Shadows move across the walls.
The door creaks open.

EXT. PARKING LOT - DAY

Cars line the lot. Nothing moves.
"""
        blocks = parse_screenplay(screenplay)
        dialogues = get_dialogue_blocks(blocks)
        assert len(dialogues) == 0
        actions = get_action_blocks(blocks)
        assert len(actions) >= 2

    def test_handles_voice_over(self):
        screenplay = """
                         NARRATOR (V.O.)
             It all started on a Tuesday.
"""
        blocks = parse_screenplay(screenplay)
        dialogues = get_dialogue_blocks(blocks)
        assert len(dialogues) == 1
        assert dialogues[0].character == "NARRATOR"

    def test_get_dialogue_blocks_helper(self):
        blocks = parse_screenplay(SAMPLE_SCREENPLAY)
        dialogues = get_dialogue_blocks(blocks)
        assert all(b.type == BlockType.DIALOGUE for b in dialogues)

    def test_get_action_blocks_helper(self):
        blocks = parse_screenplay(SAMPLE_SCREENPLAY)
        actions = get_action_blocks(blocks)
        assert all(b.type == BlockType.ACTION for b in actions)

    def test_tab_indented_screenplay(self):
        """IMSDB scripts use tab characters instead of spaces for indentation.

        Tabs must be expanded to spaces so the indentation-based regexes work.
        E.g. 5 tabs → 40 spaces (character names), 3 tabs → 24 spaces (dialogue).
        """
        # Simulate IMSDB format: 1 tab for action/headers, 5 tabs for characters, 3 tabs for dialogue
        screenplay = (
            "\tINT. CHASE HOTEL - NIGHT\r\n"
            "\r\n"
            "\tThe hotel was abandoned after a fire.\r\n"
            "\r\n"
            "\t\t\t\t\tTRINITY\r\n"
            "\t\t\tIs everything in place?\r\n"
            "\r\n"
            "\t\t\t\t\tCYPHER (V.O.)\r\n"
            "\t\t\tYou weren't supposed to relieve me.\r\n"
            "\r\n"
            "\tTrinity crouches by the window.\r\n"
        )
        blocks = parse_screenplay(screenplay)
        dialogues = get_dialogue_blocks(blocks)
        assert len(dialogues) == 2
        assert dialogues[0].character == "TRINITY"
        assert "in place" in dialogues[0].text.lower()
        assert dialogues[1].character == "CYPHER"

        actions = get_action_blocks(blocks)
        assert len(actions) >= 1
        assert any("hotel" in a.text.lower() for a in actions)

        headers = [b for b in blocks if b.type == BlockType.SCENE_HEADER]
        assert len(headers) == 1
        assert "CHASE HOTEL" in headers[0].text
