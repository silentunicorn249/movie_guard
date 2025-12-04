import { MeiliSearch } from 'meilisearch';
import type { SearchResult } from '../types';

const MEILISEARCH_HOST = import.meta.env.VITE_MEILISEARCH_HOST;
const MEILISEARCH_API_KEY = import.meta.env.VITE_MEILISEARCH_API_KEY;

const client = new MeiliSearch({
  host: MEILISEARCH_HOST,
  apiKey: MEILISEARCH_API_KEY,
});

export const searchMovies = async (query: string): Promise<SearchResult[]> => {
  if (!query || query.trim().length === 0) {
    return [];
  }

  try {
    const index = client.index("movies");
    const results = await index.search(query, {
      limit: 10,
      attributesToRetrieve: ["id", "title", "poster"],
    });

    return results.hits as unknown as SearchResult[];
  } catch (error) {
    console.error("Search error:", error);
    return [];
  }
};

export default client;
