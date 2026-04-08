import re


def movie_folder_name(movie_title: str = "", imdb_id: str = "") -> str:
    """Create a filesystem-safe folder name from movie identifiers.

    Format: ``{slugified-title}_{imdb_id}`` e.g. ``the-matrix_tt0133093``
    """
    slug = re.sub(r"[^a-z0-9]+", "-", (movie_title or "").lower().strip()).strip("-")
    if slug and imdb_id:
        return f"{slug}_{imdb_id}"
    if slug:
        return slug
    if imdb_id:
        return imdb_id
    return "unknown"
