import React from 'react';
import './LoadingSpinner.css';

interface LoadingSpinnerProps {
    size?: 'small' | 'medium' | 'large';
    center?: boolean;
}

export const LoadingSpinner: React.FC<LoadingSpinnerProps> = ({
    size = 'medium',
    center = false
}) => {
    return (
        <div className={`spinner-container ${center ? 'spinner-center' : ''}`}>
            <div className={`spinner spinner-${size}`}></div>
        </div>
    );
};
