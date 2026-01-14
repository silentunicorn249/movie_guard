import puppeteer from "puppeteer-extra";
import StealthPlugin from "puppeteer-extra-plugin-stealth";
import { Browser, Page } from "puppeteer";
import * as fs from "fs";
import * as path from "path";

// Add stealth plugin to evade detection
puppeteer.use(StealthPlugin());

export class BrowserDownloader {
  private browser: Browser | null = null;
  private downloadPath: string;

  constructor(downloadPath: string) {
    this.downloadPath = downloadPath;
  }

  async init(): Promise<void> {
    if (this.browser) return;

    this.browser = await puppeteer.launch({
      headless: true,
      args: [
        "--no-sandbox",
        "--disable-setuid-sandbox",
        "--disable-dev-shm-usage",
        "--disable-accelerated-2d-canvas",
        "--disable-gpu",
      ],
    });
  }

  async close(): Promise<void> {
    if (this.browser) {
      await this.browser.close();
      this.browser = null;
    }
  }

  async createPage(): Promise<Page> {
    if (!this.browser) {
      await this.init();
    }

    const page = await this.browser!.newPage();

    // Set download behavior
    const client = await page.target().createCDPSession();
    await client.send("Page.setDownloadBehavior", {
      behavior: "allow",
      downloadPath: this.downloadPath,
    });

    // Set realistic viewport
    await page.setViewport({
      width: 1920,
      height: 1080,
    });

    // Set user agent
    await page.setUserAgent(
      "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    );

    return page;
  }

  /**
   * Download a file from a URL using the browser
   * Returns the path to the downloaded file
   */
  async downloadFile(
    url: string,
    waitForDownloadMs: number = 15000
  ): Promise<string | null> {
    const page = await this.createPage();

    try {
      console.log(`   Navigating to: ${url}`);

      // Set up download tracking via CDP
      const client = await page.target().createCDPSession();
      
      let downloadPath: string | null = null;
      let downloadComplete = false;

      client.on('Browser.downloadProgress', (event: any) => {
        if (event.state === 'completed') {
          downloadComplete = true;
          downloadPath = path.join(this.downloadPath, path.basename(event.guid || url));
        } else if (event.state === 'canceled') {
          console.log(`   ⚠️  Download canceled`);
        }
      });

      // Navigate to trigger download
      await page.goto(url, {
        waitUntil: "domcontentloaded",
        timeout: 30000,
      });

      // Wait for download to complete or timeout
      const startTime = Date.now();
      while (!downloadComplete && (Date.now() - startTime) < waitForDownloadMs) {
        await new Promise((resolve) => setTimeout(resolve, 500));
        
        // Also check filesystem as fallback
        if (!downloadComplete && fs.existsSync(this.downloadPath)) {
          const files = fs.readdirSync(this.downloadPath);
          const newZipOrSrt = files.find(f => 
            (f.endsWith('.zip') || f.endsWith('.srt')) && 
            !f.endsWith('.crdownload') && 
            !f.endsWith('.tmp')
          );
          if (newZipOrSrt) {
            downloadPath = path.join(this.downloadPath, newZipOrSrt);
            downloadComplete = true;
            break;
          }
        }
      }

      await page.close();

      if (downloadPath && fs.existsSync(downloadPath)) {
        console.log(`   ✅ Downloaded: ${path.basename(downloadPath)}`);
        return downloadPath;
      }

      console.log(`   ⚠️  No file downloaded after ${waitForDownloadMs}ms`);
      return null;
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : "Unknown error";
      console.log(`   ❌ Download failed: ${errorMessage}`);
      await page.close();
      return null;
    }
  }

  /**
   * Click a download link and wait for file
   */
  async clickAndDownload(
    pageUrl: string,
    selector: string,
    waitForDownloadMs: number = 15000
  ): Promise<string | null> {
    const page = await this.createPage();

    try {
      console.log(`   Navigating to: ${pageUrl}`);

      await page.goto(pageUrl, {
        waitUntil: "networkidle2",
        timeout: 30000,
      });

      console.log(`   Waiting for selector: ${selector}`);
      await page.waitForSelector(selector, { timeout: 10000 });

      // Get files before download
      const filesBefore = fs.existsSync(this.downloadPath)
        ? fs.readdirSync(this.downloadPath)
        : [];

      console.log(`   Clicking download button...`);
      await page.click(selector);

      // Wait for download
      await new Promise((resolve) => setTimeout(resolve, waitForDownloadMs));

      // Get files after download
      const filesAfter = fs.existsSync(this.downloadPath)
        ? fs.readdirSync(this.downloadPath)
        : [];

      const newFiles = filesAfter.filter((f) => !filesBefore.includes(f));

      if (newFiles.length > 0) {
        const downloadedFile = path.join(this.downloadPath, newFiles[0]);
        console.log(`   ✅ Downloaded: ${newFiles[0]}`);
        return downloadedFile;
      }

      console.log(`   ⚠️  No new file detected`);
      return null;
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : "Unknown error";
      console.log(`   ❌ Download failed: ${errorMessage}`);
      return null;
    } finally {
      await page.close();
    }
  }

  /**
   * Get page content (HTML) - useful for scraping with Cheerio
   */
  async getPageContent(url: string): Promise<string | null> {
    const page = await this.createPage();

    try {
      await page.goto(url, {
        waitUntil: "networkidle2",
        timeout: 30000,
      });

      const content = await page.content();
      await page.close();
      return content;
    } catch (error) {
      await page.close();
      return null;
    }
  }
}
