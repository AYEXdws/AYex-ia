import { AnimatePresence } from 'framer-motion';
import SystemPage from './pages/SystemPage';

export default function App() {
  return (
    <div className="app-frame">
      <AnimatePresence mode="wait">
        <SystemPage key="ia" />
      </AnimatePresence>
    </div>
  );
}
