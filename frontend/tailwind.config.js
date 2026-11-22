/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        amber: {
          400: '#ff8c33',
          500: '#ff6b00',
          600: '#e65100',
          700: '#cc4400',
          900: '#4d1900',
          950: '#260c00',
        },
        obsidian: {
          950: '#070709',
          900: '#0c0c10',
          850: '#111116',
          800: '#16161d',
          700: '#21212b',
          600: '#2e2e3c',
        },
        ivory: {
          50: '#faf9f5',
          100: '#f4f3ee',
          200: '#edece8',
          300: '#dcdbd5',
          400: '#b8b7b0',
          500: '#96958e',
        },
        phosphor: {
          400: '#34d399',
          500: '#10b981',
          950: '#022c22',
        }
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', 'monospace'],
      }
    },
  },
  plugins: [],
}
