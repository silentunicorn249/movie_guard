import { MeiliSearch } from "meilisearch";
import { checkEnvVarsKiller } from "../utils/killer";

const MEILI_HOST = process.env.MEILI_HOST!;
const MEILI_PORT = process.env.MEILI_PORT!;
const MEILI_KEY = process.env.MEILI_MASTER_KEY;

checkEnvVarsKiller({ MEILI_HOST, MEILI_PORT, MEILI_KEY });

const MEILI_URL = `http://${MEILI_HOST}:${MEILI_PORT}`;

const client = new MeiliSearch({
  host: MEILI_URL,
  apiKey: MEILI_KEY,
});

const index = client.index("movies");

export const searchService = {
  /**
   * Run this ONCE when your server starts (e.g. in index.ts).
   * It configures Meilisearch to ignore heavy fields and only index what matters.
   */
  initializeIndex: async () => {
    try {
      console.log("⚡ Configuring Meilisearch...");

      // 1. OPTIMIZATION: Only index 'title' for searching.
      // This drastically reduces disk usage (ignoring poster URLs, IDs, etc).
      await index.updateSearchableAttributes(["title"]);

      // 2. UX: Allow filtering/sorting by year (optional but recommended)
      await index.updateFilterableAttributes(["year"]);
      await index.updateSortableAttributes(["year"]);

      // 3. PERFORMANCE: Remove common noise words
      await index.updateStopWords(["the", "a", "an", "and", "of", "in", "to"]);

      console.log("✅ Meilisearch configured!");
    } catch (error) {
      console.error("❌ Meilisearch setup failed (Is Docker running?)", error);
    }
  },

  /**
   * Syncs a movie to the search engine.
   * Only sends the "Preview Data".
   */
  addMovie: async (movie: any) => {
    // Map your MongoDB fields to the Search Schema
    const document = {
      id: movie._id.toString(), // Required: Must be a string
      title: movie.title,
      poster: movie.posterUrl, // For the UI Card
      year: movie.releaseYear, // For the UI Card context
    };

    // Fire and forget (we don't await this in the controller)
    return index.addDocuments([document]);
  },

  /**
   * The fuzzy search method.
   * Returns: id, title, poster, year (NO heavy data)
   */
  search: async (query: string) => {
    const result = await index.search(query, {
      limit: 10,
      attributesToRetrieve: ["id", "title", "poster", "year"],
      showMatchesPosition: true, // Useful for highlighting "Bat" in "Batman"
    });
    return result.hits;
  },

  removeMovie: async (id: string) => {
    return index.deleteDocument(id);
  },

  isHealthy: async (): Promise<boolean> => {
    try {
      const health = await client.health();
      return health.status === "available";
    } catch {
      return false;
    }
  },
};
