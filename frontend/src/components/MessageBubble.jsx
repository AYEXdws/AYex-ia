import { motion } from 'framer-motion';
import ReactMarkdown from 'react-markdown';

export default function MessageBubble({
  role,
  text,
  meta,
}) {
  const isUser = role === 'user';
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28 }}
      className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
    >
      <div
        className={[
          'min-w-0 max-w-[92%] overflow-hidden rounded-lg border px-4 py-3 text-sm leading-relaxed md:text-[15px]',
          isUser
            ? 'border-[rgba(183,43,52,0.26)] bg-[rgba(183,43,52,0.08)] text-[var(--text)] shadow-[inset_-4px_0_0_rgba(183,43,52,0.38)]'
            : 'border-[var(--line)] bg-[rgba(79,167,162,0.028)] text-[var(--text)] shadow-[inset_4px_0_0_rgba(79,167,162,0.24)]'
        ].join(' ')}
      >
        <div className="message-content whitespace-pre-wrap">
          <ReactMarkdown>{text}</ReactMarkdown>
        </div>
        {meta ? (
          <div className="mt-2 text-[11px] uppercase tracking-[0.12em] text-[var(--muted)]">{meta}</div>
        ) : null}
      </div>
    </motion.div>
  );
}
