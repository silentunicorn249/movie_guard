import pytest
from src.scraping.models import Scene, SceneType


SAMPLE_SRT = """1
00:00:41,341 --> 00:00:43,543
[TELEPHONE RINGS]

2
00:00:46,813 --> 00:00:47,947
Cypher: YEAH.

3
00:00:47,947 --> 00:00:49,516
Trinity: IS EVERYTHING IN PLACE?

4
00:01:00,927 --> 00:01:03,763
MORPHEUS BELIEVES HE IS THE ONE.

5
00:05:10,000 --> 00:05:14,000
[GUNSHOT]

6
00:05:14,500 --> 00:05:18,000
Neo: I need guns. Lots of guns.

7
00:10:30,000 --> 00:10:35,000
[SCREAMING]

8
00:10:35,500 --> 00:10:40,000
There is so much blood everywhere.

9
00:15:00,000 --> 00:15:05,000
[ROMANTIC MUSIC PLAYING]

10
00:15:05,500 --> 00:15:10,000
I love you, Trinity.
"""


SAMPLE_SCENES = [
    Scene(
        description="A man is shot during a gun battle. Blood spurts from the wound.",
        type=SceneType.GORY,
        source="kids-in-mind",
    ),
    Scene(
        description="Two characters share an intimate scene with partial nudity.",
        type=SceneType.SEXUAL,
        source="imdb",
    ),
    Scene(
        description="A character is beaten and there is graphic blood.",
        type=SceneType.GORY,
        source="does-the-dog-die",
    ),
]


@pytest.fixture
def sample_srt_text():
    return SAMPLE_SRT


@pytest.fixture
def sample_scenes():
    return SAMPLE_SCENES
