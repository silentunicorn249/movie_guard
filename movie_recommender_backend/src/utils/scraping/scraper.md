# TypeScript Scrapers Backup

## BaseScraper.ts
```typescript
import { Scene } from './types';

/**
 * Base interface for all scene scrapers
 */
export interface IScraper {
  /**
   * Scrape scenes from the source
   * @param identifier - Movie identifier (title, IMDb ID, etc.)
   * @returns Promise resolving to array of scenes
   */
  scrape(identifier: string): Promise<Scene[]>;
  
  /**
   * Get the name of this scraper source
   */
  getSourceName(): string;
}

/**
 * Abstract base class for scene scrapers
 */
export abstract class BaseScraper implements IScraper {
  protected sourceName: string;
  
  constructor(sourceName: string) {
    this.sourceName = sourceName;
  }
  
  abstract scrape(identifier: string): Promise<Scene[]>;
  
  getSourceName(): string {
    return this.sourceName;
  }
  
  /**
   * Helper method to log scraping activity
   */
  protected log(message: string): void {
    console.log(`[${this.sourceName}] ${message}`);
  }
  
  /**
   * Helper method to log errors
   */
  protected logError(error: Error | string): void {
    const errorMsg = error instanceof Error ? error.message : error;
    console.error(`[${this.sourceName}] Error: ${errorMsg}`);
  }
}

```

## ImdbScraper.ts
```typescript
import axios from 'axios';
import * as cheerio from 'cheerio';
import { BaseScraper } from './BaseScraper';
import { Scene, SceneType } from './types';

/**
 * Scraper for IMDb Parental Guide
 * Extracts scene descriptions from Violence & Gore and Sex & Nudity sections
 */
export class ImdbScraper extends BaseScraper {
  constructor() {
    super('imdb');
  }
  
  /**
   * Scrape IMDb Parental Guide for gory and sexual scenes
   * @param imdbId - IMDb ID (e.g., "tt1375666")
   * @returns Promise resolving to array of scenes
   */
  async scrape(imdbId: string): Promise<Scene[]> {
    const scenes: Scene[] = [];
    
    try {
      const url = `https://www.imdb.com/title/${imdbId}/parentalguide`;
      
      this.log(`Fetching: ${url}`);
      
      const response = await axios.get(url, {
        headers: {
          'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
          'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
          'Accept-Language': 'en-US,en;q=0.5',
        }
      });
      
      const $ = cheerio.load(response.data);
      
      // Violence & Gore
      const violenceSection = $('[data-testid="sub-section-violence"]');
      violenceSection.children('div[class*="ipc-list-card"]').each((_, el) => {
        const description = $(el as any).text().trim();
        if (description.length > 20) {
          scenes.push({
            description,
            type: SceneType.GORY,
            source: this.sourceName
          });
        }
      });
      
      // Sex & Nudity
      const sexSection = $('[data-testid="sub-section-nudity"]');
      sexSection.children('div[class*="ipc-list-card"]').each((_, el) => {
        const description = $(el as any).text().trim();
        if (description.length > 20) {
          scenes.push({
            description,
            type: SceneType.SEXUAL,
            source: this.sourceName
          });
        }
      });
      
      this.log(`Found ${scenes.length} scenes`);
    } catch (error: any) {
      this.logError(error);
    }
    
    return scenes;
  }
}

```

## DoesTheDogDieScraper.ts
```typescript
import puppeteer from 'puppeteer-extra';
import StealthPlugin from 'puppeteer-extra-plugin-stealth';
import { BaseScraper } from './BaseScraper';
import { Scene, SceneType } from './types';

// Use stealth plugin to avoid detection
puppeteer.use(StealthPlugin());

/**
 * Scraper for DoesTheDogDie website
 * Uses Puppeteer for JavaScript-heavy site
 */
export class DoesTheDogDieScraper extends BaseScraper {
  constructor() {
    super('doesthedogdie');
  }
  
  /**
   * Scrape DoesTheDogDie for gory and sexual content warnings
   * @param movieTitle - Movie title to search for
   * @returns Promise resolving to array of scenes
   */
  async scrape(movieTitle: string): Promise<Scene[]> {
    const scenes: Scene[] = [];
    let browser;
    
    try {
      this.log(`Fetching with Puppeteer for: ${movieTitle}`);
      
      browser = await puppeteer.launch({
        headless: true,
        args: ['--no-sandbox', '--disable-setuid-sandbox']
      });
      
      const page = await browser.newPage();
      
      // Set user agent
      await page.setUserAgent('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36');
      
      // Search for the movie
      await page.goto('https://www.doesthedogdie.com/', { waitUntil: 'networkidle2' });
      
      // Wait for search input and type movie title
      await page.waitForSelector('input[type="search"], input[placeholder*="Search"]', { timeout: 5000 });
      await page.type('input[type="search"], input[placeholder*="Search"]', movieTitle);
      
      // Wait a bit for results to show
      await new Promise(resolve => setTimeout(resolve, 2000));
      
      // Click on the first result
      const firstResult = await page.$('a[href*="/media/"]');
      if (firstResult) {
        await firstResult.click();
        await page.waitForNavigation({ waitUntil: 'networkidle2' });
        
        // Look for trigger categories related to gore and sex
        const categories = await page.evaluate(() => {
          const results: Array<{description: string, isGory: boolean, isSexual: boolean}> = [];
          
          // Find all category items (structure may vary, looking for common patterns)
          const categoryElements = document.querySelectorAll('[class*="category"], [class*="trigger"], .topic');
          
          categoryElements.forEach(el => {
            const text = el.textContent || '';
            const lowerText = text.toLowerCase();
            
            // Check for gore-related content
            if (lowerText.includes('gore') || lowerText.includes('blood') || 
                lowerText.includes('violence') || lowerText.includes('graphic') ||
                lowerText.includes('body horror') || lowerText.includes('death')) {
              results.push({
                description: text.trim(),
                isGory: true,
                isSexual: false
              });
            }
            
            // Check for sexual content
            if (lowerText.includes('sex') || lowerText.includes('nudity') || 
                lowerText.includes('sexual') || lowerText.includes('assault') ||
                lowerText.includes('rape') || lowerText.includes('intimate')) {
              results.push({
                description: text.trim(),
                isGory: false,
                isSexual: true
              });
            }
          });
          
          return results;
        });
        
        // Convert to Scene objects
        categories.forEach(cat => {
          if (cat.description.length > 10) {
            scenes.push({
              description: cat.description,
              type: cat.isGory ? SceneType.GORY : SceneType.SEXUAL,
              source: this.sourceName
            });
          }
        });
      }
      
      this.log(`Found ${scenes.length} scenes`);
    } catch (error: any) {
      this.logError(error);
    } finally {
      if (browser) {
        await browser.close();
      }
    }
    
    return scenes;
  }
}

```

## KidsInMindScraper.ts
```typescript
import axios from 'axios';
import * as cheerio from 'cheerio';
import { chromium, webkit } from 'playwright-extra';
import stealth from 'puppeteer-extra-plugin-stealth';
import { BaseScraper } from './BaseScraper';
import { Scene, SceneType } from './types';

// Apply stealth to both browsers
chromium.use(stealth());
webkit.use(stealth());

/**
 * Scraper for Kids-in-Mind using Playwright with multi-browser fallback
 * Tries Chromium first, then WebKit if Chromium fails
 */
export class KidsInMindScraper extends BaseScraper {
  private maxRetries = 2;
  private baseDelay = 2000;
  
  constructor() {
    super('kids-in-mind');
  }
  
  async scrape(movieTitle: string): Promise<Scene[]> {
    // Try Chromium first (best stealth support)
    this.log('Trying Chromium (primary)...');
    const chromiumScenes = await this.scrapeWithBrowser(movieTitle, 'chromium');
    
    if (chromiumScenes.length > 0) {
      return chromiumScenes;
    }
    
    // Fallback to WebKit (different fingerprint, less targeted by detection)
    this.log('Chromium failed, trying WebKit (different fingerprint)...');
    const webkitScenes = await this.scrapeWithBrowser(movieTitle, 'webkit');
    
    if (webkitScenes.length > 0) {
      return webkitScenes;
    }
    
    // Last resort: axios
    this.log('Both browsers failed, trying axios...');
    return await this.scrapeWithAxios(movieTitle);
  }
  
  private async simulateHumanBehavior(page: any): Promise<void> {
    try {
      await this.randomDelay(800, 2000);
      
      // Mouse movements
      const movements = 4 + Math.floor(Math.random() * 3);
      for (let i = 0; i < movements; i++) {
        const x = Math.floor(Math.random() * 1600) + 100;
        const y = Math.floor(Math.random() * 900) + 100;
        await page.mouse.move(x, y);
        await this.randomDelay(150, 400);
      }
      
      // Scrolling
      const scrollSteps = 4 + Math.floor(Math.random() * 3);
      for (let i = 0; i < scrollSteps; i++) {
        const scrollAmount = 250 + Math.floor(Math.random() * 350);
        await page.evaluate((scroll: number) => {
          window.scrollBy({ top: scroll, behavior: 'smooth' });
        }, scrollAmount);
        await this.randomDelay(700, 1800);
      }
      
      await page.evaluate(() => {
        window.scrollBy({ top: -400, behavior: 'smooth' });
      });
      await this.randomDelay(400, 900);
      
      await page.mouse.move(960, 540);
      await this.randomDelay(500, 1200);
    } catch (error) {
      // Ignore
    }
  }
  
  private async randomDelay(min: number, max: number): Promise<void> {
    const delay = Math.floor(Math.random() * (max - min + 1)) + min;
    await new Promise(resolve => setTimeout(resolve, delay));
  }
  
  private async scrapeWithBrowser(movieTitle: string, browserType: 'chromium' | 'webkit'): Promise<Scene[]> {
    const scenes: Scene[] = [];
    let browser;
    
    try {
      const urlTitle = this.formatTitleForUrl(movieTitle);
      const firstLetter = urlTitle.charAt(0);
      const url = `https://www.kids-in-mind.com/${firstLetter}/${urlTitle}.htm`;
      
      this.log(`Launching ${browserType} for: ${url}`);
      
      const browserEngine = browserType === 'chromium' ? chromium : webkit;
      const userAgent = browserType === 'chromium' 
        ? 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
        : 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15';
      
      browser = await browserEngine.launch({
        headless: true,
        args: [
          '--disable-blink-features=AutomationControlled',
          '--no-sandbox',
          '--disable-setuid-sandbox'
        ]
      });
      
      const context = await browser.newContext({
        viewport: { width: 1920, height: 1080 },
        userAgent,
        locale: 'en-US',
        timezoneId: 'America/New_York',
        extraHTTPHeaders: {
          'Accept-Language': 'en-US,en;q=0.9',
          'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
          'Accept-Encoding': 'gzip, deflate, br',
          'Connection': 'keep-alive'
        }
      });
      
      const page = await context.newPage();
      
      // Anti-detection
      await page.addInitScript(() => {
        Object.defineProperty(navigator, 'webdriver', {
          get: () => undefined
        });
        
        if (typeof (window as any).chrome === 'undefined') {
          (window as any).chrome = { runtime: {} };
        }
      });
      
      this.log('Navigating...');
      
      // Navigate with extended timeout
      const response = await page.goto(url, { 
        waitUntil: 'domcontentloaded',
        timeout: 45000
      });
      
      const status = response?.status();
      this.log(`Status: ${status}`);
      
      // Wait a bit for any dynamic content
      await this.randomDelay(2000, 4000);
      
      // Check for Cloudflare
      const currentUrl = page.url();
      const content = await page.content();
      
      if (currentUrl.includes('__cf_chl') || content.includes('Checking your browser')) {
        this.log('Cloudflare detected, simulating behavior...');
        await this.simulateHumanBehavior(page);
        
        // Wait for challenge
        for (let i = 0; i < 3; i++) {
          await this.randomDelay(5000, 8000);
          const newContent = await page.content();
          if (!newContent.includes('Checking your browser')) {
            this.log('Challenge passed!');
            break;
          }
          this.log(`Waiting for challenge... (${i + 1}/3)`);
        }
      } else {
        await this.simulateHumanBehavior(page);
      }
      
      // Extract content
      const finalContent = await page.content();
      const $ = cheerio.load(finalContent);
      
      const paragraphs = $('p');
      this.log(`Found ${paragraphs.length} paragraphs`);
      
      if (paragraphs.length < 5) {
        this.log('Too few paragraphs - blocked');
        return scenes;
      }
      
      // Extract scenes
      $('p').each((_, el) => {
        const text = $(el).text();
        
        if (text.includes('VIOLENCE/GORE')) {
          scenes.push(...this.extractScenes(text, SceneType.GORY));
        }
        
        if (text.includes('SEX/NUDITY')) {
          scenes.push(...this.extractScenes(text, SceneType.SEXUAL));
        }
      });
      
      this.log(`Extracted ${scenes.length} scenes via ${browserType}`);
      
    } catch (error: any) {
      this.logError(`${browserType} error: ${error.message}`);
    } finally {
      if (browser) {
        await browser.close();
      }
    }
    
    return scenes;
  }
  
  private async scrapeWithAxios(movieTitle: string): Promise<Scene[]> {
    const scenes: Scene[] = [];
    
    for (let attempt = 0; attempt <= this.maxRetries; attempt++) {
      try {
        const urlTitle = this.formatTitleForUrl(movieTitle);
        const firstLetter = urlTitle.charAt(0);
        const url = `https://www.kids-in-mind.com/${firstLetter}/${urlTitle}.htm`;
        
        if (attempt > 0) this.log(`Axios retry ${attempt}/${this.maxRetries}`);
        else this.log(`Fetching: ${url}`);
        
        const response = await axios.get(url, {
          headers: {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9'
          },
          timeout: 10000
        });
        
        const $ = cheerio.load(response.data);
        
        $('p').each((_, el) => {
          const text = $(el).text();
          if (text.includes('VIOLENCE/GORE')) {
            scenes.push(...this.extractScenes(text, SceneType.GORY));
          }
          if (text.includes('SEX/NUDITY')) {
            scenes.push(...this.extractScenes(text, SceneType.SEXUAL));
          }
        });
        
        this.log(`Found ${scenes.length} scenes via axios`);
        return scenes;
        
      } catch (error: any) {
        if (error.response?.status === 403) {
          this.logError(`403 (attempt ${attempt + 1})`);
          if (attempt < this.maxRetries) {
            const delay = this.baseDelay * Math.pow(2, attempt) + Math.random() * 1000;
            await new Promise(resolve => setTimeout(resolve, delay));
          }
        } else {
          this.logError(error);
          break;
        }
      }
    }
    
    return scenes;
  }
  
  private formatTitleForUrl(title: string): string {
    return title.toLowerCase().replace(/[^a-z0-9\s-]/g, '').replace(/\s+/g, '-').replace(/-+/g, '-');
  }
  
  private extractScenes(text: string, type: SceneType): Scene[] {
    const scenes: Scene[] = [];
    const sceneParts = text.split('►').slice(1);
    
    sceneParts.forEach(part => {
      const description = part.trim();
      if (description.length > 20) {
        scenes.push({ description, type, source: this.sourceName });
      }
    });
    
    return scenes;
  }
}

```

## index.ts
```typescript
import { KidsInMindScraper } from './KidsInMindScraper';
import { ImdbScraper } from './ImdbScraper';
import { DoesTheDogDieScraper } from './DoesTheDogDieScraper';
import { ScraperOptions, ScraperResult, Scene } from './types';

/**
 * Main function to scrape movie scenes from all available sources
 * @param options - Scraping options with movie title and/or IMDb ID
 * @returns Promise resolving to aggregated results from all scrapers
 */
export async function scrapeMovieScenes(options: ScraperOptions): Promise<ScraperResult> {
  const allScenes: Scene[] = [];
  const errors: string[] = [];
  
  // Initialize scrapers
  const kidsInMindScraper = new KidsInMindScraper();
  const imdbScraper = new ImdbScraper();
  const doesTheDogDieScraper = new DoesTheDogDieScraper();
  
  // Scrape Kids-in-Mind if movie title provided
  if (options.movieTitle) {
    try {
      const kimScenes = await kidsInMindScraper.scrape(options.movieTitle);
      allScenes.push(...kimScenes);
    } catch (error: any) {
      errors.push(`${kidsInMindScraper.getSourceName()}: ${error.message}`);
    }
  }
  
  // Scrape IMDb if IMDb ID provided
  if (options.imdbId) {
    try {
      const imdbScenes = await imdbScraper.scrape(options.imdbId);
      allScenes.push(...imdbScenes);
    } catch (error: any) {
      errors.push(`${imdbScraper.getSourceName()}: ${error.message}`);
    }
  }
  
  // Scrape DoesTheDogDie if movie title provided
  if (options.movieTitle) {
    try {
      const dtddScenes = await doesTheDogDieScraper.scrape(options.movieTitle);
      allScenes.push(...dtddScenes);
    } catch (error: any) {
      errors.push(`${doesTheDogDieScraper.getSourceName()}: ${error.message}`);
    }
  }
  
  // Deduplicate scenes based on similar descriptions
  const uniqueScenes = deduplicateScenes(allScenes);
  
  return {
    scenes: uniqueScenes,
    errors
  };
}

/**
 * Remove duplicate scenes based on description similarity
 */
function deduplicateScenes(scenes: Scene[]): Scene[] {
  const unique: Scene[] = [];
  
  for (const scene of scenes) {
    // Check if a very similar scene already exists
    const isDuplicate = unique.some(existing => {
      // Simple similarity check: if descriptions share >80% of words
      const words1 = new Set(scene.description.toLowerCase().split(/\s+/));
      const words2 = new Set(existing.description.toLowerCase().split(/\s+/));
      
      const intersection = new Set([...words1].filter(x => words2.has(x)));
      const similarity = intersection.size / Math.max(words1.size, words2.size);
      
      return similarity > 0.8 && scene.type === existing.type;
    });
    
    if (!isDuplicate) {
      unique.push(scene);
    }
  }
  
  return unique;
}

// Export everything needed
export * from './types';
export { KidsInMindScraper } from './KidsInMindScraper';
export { ImdbScraper } from './ImdbScraper';
export { DoesTheDogDieScraper } from './DoesTheDogDieScraper';
export { BaseScraper, IScraper } from './BaseScraper';

```

## types.ts
```typescript
/**
 * Scene type enumeration
 */
export enum SceneType {
  GORY = 'GORY',
  SEXUAL = 'SEXUAL'
}

/**
 * Scene interface representing a gory or sexual scene
 */
export interface Scene {
  description: string;
  type: SceneType;
  source: string;
}

/**
 * Options for scraping movie scenes
 */
export interface ScraperOptions {
  movieTitle?: string;
  imdbId?: string;
}

/**
 * Result from scraping operations
 */
export interface ScraperResult {
  scenes: Scene[];
  errors: string[];
}

```

