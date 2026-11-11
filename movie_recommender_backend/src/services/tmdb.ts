const TMDB_API_KEY = process.env.TMDB_API_KEY;
const TMDB_BASE_URL = 'https://api.themoviedb.org/3';
const TMDB_IMAGE_BASE = 'https://image.tmdb.org/t/p/w500';

/**
 * Fetches the poster URL for a movie using its IMDB ID.
 * Returns null if the key is missing, the movie isn't found, or the request fails.
 */
export async function fetchPosterByImdbId(imdbId: string): Promise<string | null> {
  if (!TMDB_API_KEY) return null;

  try {
    const url = `${TMDB_BASE_URL}/find/${imdbId}?external_source=imdb_id&api_key=${TMDB_API_KEY}`;
    const res = await fetch(url);
    if (!res.ok) return null;

    const data = await res.json() as { movie_results: { poster_path?: string }[] };
    const movie = data.movie_results?.[0];
    if (!movie?.poster_path) return null;

    return `${TMDB_IMAGE_BASE}${movie.poster_path}`;
  } catch {
    return null;
  }
}
