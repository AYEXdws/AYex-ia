import { motion } from 'framer-motion';

export default function TypingDots() {
  return (
    <div className="typing-dots" aria-label="AYEX-IA yanıt yazıyor">
      {[0, 1, 2].map((i) => (
        <motion.span
          key={i}
          animate={{ opacity: [0.3, 0.82, 0.3], y: [0, -2, 0] }}
          transition={{ duration: 1.35, repeat: Infinity, delay: i * 0.18 }}
        />
      ))}
    </div>
  );
}
