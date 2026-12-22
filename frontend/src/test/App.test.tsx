import { render, screen, waitFor } from '@testing-library/react';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import App from '../App';

describe('DocuVerify IDP App', () => {
  beforeEach(() => {
    globalThis.fetch = vi.fn((url: RequestInfo | URL) => {
      const s = String(url);
      if (s.includes('/api/health')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            status: 'ok',
            app_name: 'DocuVerify IDP',
            version: '1.0.0',
            database: 'ok',
            tesseract_available: false,
            tesseract_version: null,
            opencv_version: '4.10.0',
            pdfium_available: true,
            ai_fallback_enabled: false,
            ai_fallback_provider: null,
          }),
        } as Response);
      }
      if (s.includes('/api/dashboard/metrics')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            total_processed: 0,
            auto_pass_rate: 0,
            needs_review_count: 0,
            verified_count: 0,
            duplicates_blocked: 0,
            rejected_count: 0,
            total_verified_value: 0,
            total_pipeline_value: 0,
            total_cgst: 0,
            total_sgst: 0,
            total_igst: 0,
            total_gst: 0,
            avg_confidence: 0,
            avg_processing_ms: 0,
            vendor_spend: [],
            failure_reasons: [],
            status_split: [],
            monthly_trend: [],
          }),
        } as Response);
      }
      return Promise.resolve({
        ok: true,
        json: async () => [],
      } as Response);
    }) as typeof fetch;
  });

  it('renders brand header and 1-click demo launch hero', async () => {
    render(<App />);
    expect(screen.getByText('DocuVerify IDP')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText(/Launch the 5-Document Live IDP Demo Pack/i)).toBeInTheDocument();
    });
  });
});
