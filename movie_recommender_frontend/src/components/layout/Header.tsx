import React from 'react';
import { Link } from 'react-router-dom';
import { SearchBar } from '../search/SearchBar';
import './Header.css';

export const Header: React.FC = () => {
    return (
        <header className="header">
            <div className="header-container">
                <Link to="/" className="header-logo">
                    <span className="logo-icon">🎬</span>
                    <span className="logo-text">MovieGuard</span>
                </Link>

                <SearchBar />

                <nav className="header-nav">
                    <Link to="/movies" className="nav-link">Movies</Link>
                </nav>
            </div>
        </header>
    );
};
