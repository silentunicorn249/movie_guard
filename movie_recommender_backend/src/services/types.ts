import { AxiosRequestConfig } from 'axios';

/**
 * Interface for subtitle source providers
 * Each subtitle source (YIFY, Subdl, OpenSubtitles) implements this interface
 */
export interface SubtitleSource {
    /** Name of the subtitle source */
    readonly name: string;
    
    /**
     * Download subtitles for a movie
     * @param imdbId - IMDb ID (e.g., 'tt0133093')
     * @param language - Subtitle language (default: 'English')
     * @returns Path to downloaded subtitle file or null if failed
     */
    download(imdbId: string, context?: any, language?: string): Promise<string | null>;
}

/**
 * Result of subtitle download attempt
 */
export interface SubtitleDownloadResult {
    success: boolean;
    path?: string;
    error?: string;
    source?: string;
    isSDH?: boolean;
}

/**
 * Subtitle metadata found during scraping
 */
export interface SubtitleMetadata {
    link: string;
    name: string;
    isSDH: boolean;
    rating?: number;
    score: number;
}

/**
 * Configuration for subtitle downloader
 */
export interface SubtitleDownloaderConfig {
    subtitleDir: string;
    userAgent: string;
    defaultLanguage: string;
    timeout: number;
}

/**
 * HTTP request configuration with required headers
 */
export interface SubtitleRequestConfig extends AxiosRequestConfig {
    headers: {
        'User-Agent': string;
        'Accept'?: string;
        'Accept-Language'?: string;
        'Referer'?: string;
    };
}

/**
 * Test movie data
 */
export interface TestMovie {
    title: string;
    imdbId: string;
}

/**
 * Test result for a single movie
 */
export interface TestResult {
    movie: string;
    imdbId: string;
    success: boolean;
    path?: string;
    error?: string;
}
