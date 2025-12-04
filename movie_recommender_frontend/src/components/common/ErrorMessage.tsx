import React from 'react';
import './ErrorMessage.css';

interface ErrorMessageProps {
    message: string;
    onRetry?: () => void;
}

export const ErrorMessage: React.FC<ErrorMessageProps> = ({ message, onRetry }) => {
    return (
        <div className="error-message">
            <div className="error-icon">⚠️</div>
            <div className="error-text">{message}</div>
            {onRetry && (
                <button className="error-retry" onClick={onRetry}>
                    Retry
                </button>
            )}
        </div>
    );
};
