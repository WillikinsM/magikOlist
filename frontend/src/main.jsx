import { render } from 'preact';
import { App } from './App';
import './index.css';

render(<App />, document.getElementById('app'));

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      // Service worker registration is optional (e.g. non-HTTPS LAN IPs)
    });
  });
}
