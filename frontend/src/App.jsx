import { AnimatePresence } from 'framer-motion';
import SystemPage from './pages/SystemPage';

export default function App() {
  return (
    <div className="app-frame h-screen w-screen overflow-hidden bg-ayex-black text-white">
      <AnimatePresence mode="wait">
        <SystemPage key="ia" />
      </AnimatePresence>
    </div>
  );
}
