import React from 'react';
import { HeroWaves } from './FX.jsx';
import UploadZone from './UploadZone.jsx';

export default function HeroSection({ onEnterApp }) {
  return (
    <div className="hero">
      <div className="horizon-glow" />
      <HeroWaves />

      <div className="container">
        <div className="hero-inner">
          <div className="eyebrow">FORENSIC INTEGRITY LAYER · LOCAL PIPELINE</div>
          <h1>FORENSIQ</h1>
          <h2>
            <span style={{ color: 'var(--text-dim)' }}>AI-powered </span>
            <span className="grad-text">document forgery detection</span>
          </h2>
          <p className="hero-sub">
            Five independent forensic signals — error-level analysis, CNN inference with GradCAM,
            MSER font consistency, structural metadata checks, and 6-script OCR — combined through
            a trained-aware 4-signal weighted ensemble into a single explainable verdict.
          </p>
          <div className="hero-actions">
            {/* Primary CTA linking to the repository */}
            <a
              className="cta github-cta"
              href="https://github.com/Yeetl3r/FORENSIQ"
              target="_blank"
              rel="noopener noreferrer"
            >
              {/* Inline GitHub Invertocat SVG — no external CDN, no img tag */}
              <svg
                width="18" height="18" viewBox="0 0 24 24"
                fill="currentColor" aria-hidden="true"
                style={{ verticalAlign: 'middle', flexShrink: 0 }}
              >
                <path d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0 0 24 12c0-6.63-5.37-12-12-12z" />
              </svg>
              FORENSIQ on GitHub
            </a>
            <button className="cta cta-ghost" onClick={onEnterApp}>View Demo Report</button>
          </div>

          <div className="hero-upload">
            <UploadZone onUploaded={onEnterApp} compact />
          </div>

          <div className="stat-row">
            <div className="stat-card">
              <div className="stat-label">FORENSIC SIGNALS</div>
              <div className="stat-value">5<span className="unit"> (4 weighted)</span></div>
              <div className="stat-desc">ELA, EfficientNet-B0 with GradCAM, MSER font consistency, structural metadata, and regional OCR.</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">SPATIAL TIMELINE</div>
              <div className="stat-value">10<span className="unit"> strips / page</span></div>
              <div className="stat-desc">Per-page ELA residual strip profiles paired with pixel-level ELA and GradCAM overlays.</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">REGIONAL SCRIPTS</div>
              <div className="stat-value">6<span className="unit"> supported</span></div>
              <div className="stat-desc">Tamil, Hindi, Telugu, Kannada, Malayalam, English — Gemini Vision with offline EasyOCR fallback.</div>
            </div>
          </div>

          <div className="feature-strip">
            <div className="feature-strip-item"><span>4-SIGNAL</span><span>WEIGHTED ENSEMBLE</span></div>
            <div className="feature-strip-item"><span>ELA + GRADCAM</span><span>HEATMAPS</span></div>
            <div className="feature-strip-item"><span>ON-PREM</span><span>DEPLOYABLE</span></div>
            <div className="feature-strip-item"><span>OFFLINE OCR</span><span>EASYOCR FALLBACK</span></div>
            <div className="feature-strip-item"><span>MULTI-PAGE</span><span>PDF &amp; BATCH</span></div>
          </div>
        </div>
      </div>
    </div>
  );
}
