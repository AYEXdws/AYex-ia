import { AnimatePresence } from 'framer-motion';
import ProductErrorBoundary from './components/ProductErrorBoundary';
import SystemPage from './pages/SystemPage';

export default function App() {
  return (
    <ProductErrorBoundary>
      <div className="app-frame">
        <AnimatePresence mode="wait">
          <SystemPage key="ia" />
        </AnimatePresence>
      </div>
    </ProductErrorBoundary>
  );
}
