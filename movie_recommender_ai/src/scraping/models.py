from enum import Enum
from typing import List, Optional
from pydantic import BaseModel

class SceneType(str, Enum):
    GORY = "GORY"
    SEXUAL = "SEXUAL"

class Scene(BaseModel):
    description: str
    type: SceneType
    source: str

class ScraperOptions(BaseModel):
    movie_title: Optional[str] = None
    imdb_id: Optional[str] = None

class ScraperResult(BaseModel):
    scenes: List[Scene] = []
    errors: List[str] = []
