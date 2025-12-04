import { ITimestamp } from "../schemas/Timestamp";

/**
 * Simulates calling OpenAI/Python Scraper
 * Returns a list of timestamps after a 3-second delay
 */
export const mockGenerateTimestamps = async (movieTitle: string): Promise<ITimestamp[]> => {
  console.log(`[Mock AI] Analysis started for: "${movieTitle}"...`);
  
  // 1. Simulate Network/Processing Latency (3 seconds)
  await new Promise(resolve => setTimeout(resolve, 3000));

  // 2. Return Dummy Data (Hardcoded based on your Enum)
  // These will populate the movie automatically
  return [
    {
      start: 120,
      end: 140,
      category: 'VIOLENCE',
      description: `[AI Generated] Intense action sequence involving ${movieTitle} characters.`,
      spoiler: false
    },
    {
      start: 500,
      end: 510,
      category: 'PROFANITY',
      description: '[AI Generated] Strong language used during argument.',
      spoiler: false
    },
    {
      start: 900,
      end: 960,
      category: 'SEX',
      description: '[AI Generated] Intimate scene relevant to plot.',
      spoiler: true
    }
  ];
};