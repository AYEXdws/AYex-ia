import { motion } from 'framer-motion';

export default function AyexBrand({ compact = false, inverse = false }) {
  return (
    <div className={`ayex-brand ${compact ? 'ayex-brand-compact' : ''} ${inverse ? 'ayex-brand-inverse' : ''}`}>
      <motion.div
        className="ayex-mark"
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        aria-hidden="true"
      >
        <span>A</span>
        <motion.i
          animate={{ scaleY: [0.72, 1, 0.72] }}
          transition={{ duration: 4.8, repeat: Infinity, ease: 'easeInOut' }}
        />
      </motion.div>
      <div className="ayex-wordmark">
        <strong>AYEX-IA</strong>
        <span>OS</span>
      </div>
    </div>
  );
}
