export default function BackgroundFX({ variant = 'desk' }) {
  const base =
    variant === 'public'
      ? 'linear-gradient(120deg, rgba(183,43,52,.055), transparent 30%), linear-gradient(180deg, rgba(7,19,21,.98), rgba(4,8,10,.99))'
      : 'linear-gradient(120deg, rgba(183,43,52,.04), transparent 26%), linear-gradient(180deg, rgba(7,19,21,.98), rgba(4,8,10,.99))';

  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="absolute inset-0" style={{ backgroundImage: base }} />
      <div
        className="absolute inset-0 opacity-10"
        style={{
          backgroundImage:
            'linear-gradient(rgba(169,212,207,.02) 1px, transparent 1px), linear-gradient(90deg, rgba(169,212,207,.014) 1px, transparent 1px)',
          backgroundSize: '112px 112px'
        }}
      />
      <div className="absolute left-[8%] right-[8%] top-[18%] h-px bg-[linear-gradient(90deg,transparent,rgba(169,212,207,.1),rgba(183,43,52,.08),transparent)]" />
      <div className="absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(169,212,207,.12),rgba(183,43,52,.08),transparent)]" />
    </div>
  );
}
