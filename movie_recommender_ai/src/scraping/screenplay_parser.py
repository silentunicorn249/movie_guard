"""Parse raw screenplay text into structured blocks (scene headers, action, dialogue)."""

import re
from enum import Enum
from typing import List

from pydantic import BaseModel


class BlockType(str, Enum):
    SCENE_HEADER = "SCENE_HEADER"
    ACTION = "ACTION"
    DIALOGUE = "DIALOGUE"


class ScreenplayBlock(BaseModel):
    """A single structural block from a parsed screenplay."""
    type: BlockType
    text: str
    character: str = ""  # Only set for DIALOGUE blocks
    position_index: int  # Sequential position in the script (0-based)


# Scene header pattern: INT./EXT. at start of line, optionally with variants
_SCENE_HEADER_RE = re.compile(
    r"^\s*(INT\.?|EXT\.?|INT\./EXT\.?|I/E\.?)\s+.+",
    re.IGNORECASE,
)

# Character name: all-caps word(s) on a line by itself, possibly with (V.O.), (O.S.), (CONT'D)
_CHARACTER_RE = re.compile(
    r"^\s{10,}([A-Z][A-Z\s\'.]+?)(?:\s*\((?:V\.?O\.?|O\.?S\.?|CONT'?D?|O\.?C\.?)\))?\s*$"
)

# Dialogue: indented text following a character name (typically 25-35 spaces indent, but
# we use a lighter heuristic: 10+ leading spaces that aren't all-caps)
_DIALOGUE_INDENT_RE = re.compile(r"^\s{10,}\S")

# Parenthetical: (beat), (sighing), etc.
_PARENTHETICAL_RE = re.compile(r"^\s*\(.*?\)\s*$")


def parse_screenplay(raw_text: str) -> List[ScreenplayBlock]:
    """Parse raw screenplay text into a sequence of structured blocks.

    The parser identifies three block types:
    - SCENE_HEADER: INT./EXT. sluglines that mark new scenes
    - DIALOGUE: Character name + spoken lines
    - ACTION: Everything else (visual descriptions, transitions, etc.)

    Returns blocks in document order with sequential position indices.
    """
    # Expand tabs to spaces so indentation-based regex patterns work correctly.
    # IMSDB scripts use tab characters (e.g. 5 tabs for character names),
    # which would only count as 5 whitespace chars without expansion.
    raw_text = raw_text.expandtabs()
    lines = raw_text.split("\n")
    blocks: List[ScreenplayBlock] = []
    position = 0

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip empty lines
        if not stripped:
            i += 1
            continue

        # 1. Scene header
        if _SCENE_HEADER_RE.match(line):
            blocks.append(ScreenplayBlock(
                type=BlockType.SCENE_HEADER,
                text=stripped,
                position_index=position,
            ))
            position += 1
            i += 1
            continue

        # 2. Character name → start collecting dialogue
        char_match = _CHARACTER_RE.match(line)
        if char_match:
            character_name = char_match.group(1).strip()
            dialogue_lines = []
            i += 1

            # Collect subsequent indented lines as dialogue
            while i < len(lines):
                next_line = lines[i]
                next_stripped = next_line.strip()

                if not next_stripped:
                    # Empty line might end the dialogue block
                    # Peek ahead to see if dialogue continues
                    if i + 1 < len(lines) and _DIALOGUE_INDENT_RE.match(lines[i + 1]):
                        i += 1
                        continue
                    break

                if _PARENTHETICAL_RE.match(next_stripped):
                    # Skip parentheticals but stay in dialogue
                    i += 1
                    continue

                if _DIALOGUE_INDENT_RE.match(next_line) and not _CHARACTER_RE.match(next_line):
                    dialogue_lines.append(next_stripped)
                    i += 1
                else:
                    break

            if dialogue_lines:
                blocks.append(ScreenplayBlock(
                    type=BlockType.DIALOGUE,
                    text=" ".join(dialogue_lines),
                    character=character_name,
                    position_index=position,
                ))
                position += 1
            continue

        # 3. Everything else is ACTION
        action_lines = [stripped]
        i += 1

        while i < len(lines):
            next_line = lines[i]
            next_stripped = next_line.strip()

            if not next_stripped:
                break
            if _SCENE_HEADER_RE.match(next_line):
                break
            if _CHARACTER_RE.match(next_line):
                break
            action_lines.append(next_stripped)
            i += 1

        action_text = " ".join(action_lines)
        if len(action_text) > 10:
            blocks.append(ScreenplayBlock(
                type=BlockType.ACTION,
                text=action_text,
                position_index=position,
            ))
            position += 1

    return blocks


def get_dialogue_blocks(blocks: List[ScreenplayBlock]) -> List[ScreenplayBlock]:
    """Extract only dialogue blocks, preserving order."""
    return [b for b in blocks if b.type == BlockType.DIALOGUE]


def get_action_blocks(blocks: List[ScreenplayBlock]) -> List[ScreenplayBlock]:
    """Extract only action blocks, preserving order."""
    return [b for b in blocks if b.type == BlockType.ACTION]
