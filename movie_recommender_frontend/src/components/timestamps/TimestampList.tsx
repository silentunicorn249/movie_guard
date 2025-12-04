import React from 'react';
import { CategoryBadge } from './CategoryBadge';
import type { Timestamp } from '../../types';
import './TimestampList.css';

interface TimestampListProps {
    timestamps: Timestamp[];
}

export const TimestampList: React.FC<TimestampListProps> = ({ timestamps }) => {
    const formatTime = (seconds: number) => {
        const mins = Math.floor(seconds / 60);
        const secs = seconds % 60;
        return `${mins}:${secs.toString().padStart(2, '0')}`;
    };

    if (timestamps.length === 0) {
        return (
            <div className="timestamps-empty">
                <p>No timestamps yet. Add one to help others know about sensitive content!</p>
            </div>
        );
    }

    return (
        <div className="timestamp-list">
            {timestamps.map((timestamp, index) => (
                <div key={timestamp._id || index} className="timestamp-item">
                    <div className="timestamp-header">
                        <CategoryBadge category={timestamp.category} />
                        <span className="timestamp-time">
                            {formatTime(timestamp.start)} - {formatTime(timestamp.end)}
                        </span>
                    </div>

                    <div className="timestamp-description">
                        {timestamp.description}
                        {timestamp.spoiler && (
                            <span className="spoiler-badge">⚠️ Spoiler</span>
                        )}
                    </div>
                </div>
            ))}
        </div>
    );
};
