import React from 'react';
import type { TimestampCategory } from '../../types';
import './CategoryBadge.css';

interface CategoryBadgeProps {
    category: TimestampCategory;
    size?: 'small' | 'medium';
}

const categoryConfig: Record<TimestampCategory, { color: string; emoji: string }> = {
    SEX: { color: '#9b59b6', emoji: '💋' },
    VIOLENCE: { color: '#e74c3c', emoji: '⚔️' },
    GORE: { color: '#c0392b', emoji: '🩸' },
    PROFANITY: { color: '#e67e22', emoji: '🤬' },
};

export const CategoryBadge: React.FC<CategoryBadgeProps> = ({ category, size = 'medium' }) => {
    const config = categoryConfig[category];

    return (
        <span className={`category-badge category-${category.toLowerCase()} size-${size}`}>
            <span className="category-emoji">{config.emoji}</span>
            <span className="category-label">{category}</span>
        </span>
    );
};
