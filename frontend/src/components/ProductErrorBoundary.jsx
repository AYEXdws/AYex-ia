import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import AyexBrand from './AyexBrand';

export default class ProductErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { failed: false };
  }

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch() {
    if (import.meta.env.DEV) {
      console.error('AYEX-IA product boundary activated');
    }
  }

  render() {
    if (!this.state.failed) return this.props.children;

    return (
      <main className="product-error" role="alert">
        <section className="product-error-panel">
          <AyexBrand />
          <span className="product-error-icon" aria-hidden="true">
            <AlertTriangle size={22} strokeWidth={1.7} />
          </span>
          <h1>Bu çalışma alanı açılamadı.</h1>
          <p>Özel hata ayrıntıları gösterilmedi. Oturum verilerin korunuyor; arayüzü güvenli biçimde yeniden yükleyebilirsin.</p>
          <button type="button" className="primary-button" onClick={() => window.location.reload()}>
            <RefreshCw size={16} aria-hidden="true" />
            Arayüzü yeniden yükle
          </button>
        </section>
      </main>
    );
  }
}
