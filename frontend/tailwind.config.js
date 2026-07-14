/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ayex: {
          black: '#06090b',
          ink: '#0a1113',
          panel: '#081113',
          line: '#2f6867',
          mist: '#f4f1ea',
          turquoise: '#4fa7a2',
          red: '#b72b34',
          gold: '#d6b36a',
          moss: '#7e9d83'
        }
      },
      boxShadow: {
        panel: '0 24px 80px rgba(0, 0, 0, 0.28)',
        inset: 'inset 0 1px 0 rgba(255,255,255,0.05)'
      },
      backdropBlur: {
        glass: '18px'
      },
      fontFamily: {
        sans: ['"Avenir Next"', '"Helvetica Neue"', 'Arial', 'ui-sans-serif', 'system-ui'],
        display: ['"Iowan Old Style"', '"Palatino Linotype"', '"Book Antiqua"', 'Georgia', 'serif'],
        mono: ['"SF Mono"', 'Menlo', 'Monaco', 'Consolas', 'monospace']
      }
    }
  },
  plugins: []
};
