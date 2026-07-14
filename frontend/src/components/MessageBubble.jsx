import { motion } from 'framer-motion';
import ReactMarkdown from 'react-markdown';

export default function MessageBubble({ role, text, meta, timestamp, historical = false }) {
  const isUser = role === 'user';
  const visibleMeta = !isUser ? buildVisibleMeta({ meta, timestamp, historical }) : '';
  return (
    <motion.article
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className={`message-row ${isUser ? 'is-user' : 'is-assistant'}`}
    >
      {!isUser ? <div className="message-avatar" aria-hidden="true">A</div> : null}
      <div className="message-body">
        <div className="message-content"><ReactMarkdown>{String(text || '')}</ReactMarkdown></div>
        {visibleMeta ? <div className="message-meta">{visibleMeta}</div> : null}
      </div>
    </motion.article>
  );
}

function buildVisibleMeta({ meta, timestamp, historical }) {
  const parts = [];
  const formattedTimestamp = formatTimestamp(timestamp);
  if (historical) {
    parts.push(formattedTimestamp ? `Arşiv · ${formattedTimestamp}` : 'Arşiv kaydı');
    return parts.join(' · ');
  }
  if (formattedTimestamp) parts.push(formattedTimestamp);
  if (meta) parts.push(meta);
  return parts.join(' · ');
}

function formatTimestamp(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat('tr-TR', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}
