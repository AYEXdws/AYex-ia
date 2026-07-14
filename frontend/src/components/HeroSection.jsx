import { motion } from 'framer-motion';
import BackgroundFX from './BackgroundFX';
import SignatureLogo from './SignatureLogo';

export default function HeroSection({ onEnter }) {
  return (
    <motion.section
      className="relative flex h-full w-full items-center justify-center px-6"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0, scale: 1.03 }}
      transition={{ duration: 0.55 }}
    >
      <BackgroundFX />
      <div className="relative z-10 mx-auto flex max-w-4xl flex-col items-center text-center">
        <motion.p
          className="mb-5 rounded-full border border-[var(--line)] bg-white/[0.03] px-4 py-1 text-xs tracking-[0.2em] text-[var(--accent-strong)]"
          initial={{ y: 18, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ delay: 0.2 }}
        >
          KİŞİSEL OPERASYON SİSTEMİ
        </motion.p>

        <motion.h1
          className="font-display text-6xl text-[var(--text)] md:text-7xl"
          initial={{ y: 22, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ delay: 0.32, duration: 0.7 }}
        >
          <span>AYEX-IA</span>
        </motion.h1>

        <motion.p
          className="mt-4 max-w-xl text-base leading-8 text-[var(--muted)] md:text-lg"
          initial={{ y: 20, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ delay: 0.45 }}
        >
          Kontrol duygusu, karar netliği ve kişisel operasyon hafızası.
        </motion.p>

        <motion.div
          className="mt-10"
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.6 }}
        >
          <SignatureLogo />
        </motion.div>

        <motion.button
          onClick={onEnter}
          className="soft-button mt-12 rounded-lg px-8 py-3 text-sm font-semibold tracking-[0.16em]"
          initial={{ opacity: 0, y: 22 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.72 }}
          whileTap={{ scale: 0.98 }}
        >
          SİSTEMİ AÇ
        </motion.button>
      </div>
    </motion.section>
  );
}
