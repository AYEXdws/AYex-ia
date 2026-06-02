import { AnimatePresence } from 'framer-motion';
import SystemPage from './pages/SystemPage';

export default function App() {
  return (
    <div className="min-h-screen w-screen overflow-x-hidden bg-ayex-black text-white">
      <AnimatePresence mode="wait">
        <SystemPage key="ia" />
      </AnimatePresence>
    </div>
  );
}
