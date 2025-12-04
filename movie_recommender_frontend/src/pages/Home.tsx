import React from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../components/common/Button';
import './Home.css';

export const Home: React.FC = () => {
    return (
        <div className="home-page">
            <div className="hero-section">
                <h1 className="hero-title">
                    <span className="hero-icon">🎬</span>
                    MovieGuard
                </h1>
                <p className="hero-subtitle">
                    Know Before You Watch - Community-Driven Content Warnings
                </p>
                <p className="hero-description">
                    Browse movies with detailed timestamps for sensitive content. Help others
                    make informed viewing choices by contributing content warnings.
                </p>
                <Link to="/movies">
                    <Button>Browse Movies</Button>
                </Link>
            </div>

            <div className="features-section">
                <div className="feature-card">
                    <div className="feature-icon">⏱️</div>
                    <h3>Timestamp Warnings</h3>
                    <p>Precise time markers for violence, profanity, and other sensitive content</p>
                </div>
                <div className="feature-card">
                    <div className="feature-icon">🤖</div>
                    <h3>AI-Powered</h3>
                    <p>Automatic timestamp generation using advanced AI for new movies</p>
                </div>
                <div className="feature-card">
                    <div className="feature-icon">🔍</div>
                    <h3>Instant Search</h3>
                    <p>Lightning-fast, typo-tolerant search powered by MeiliSearch</p>
                </div>
            </div>
        </div>
    );
};
