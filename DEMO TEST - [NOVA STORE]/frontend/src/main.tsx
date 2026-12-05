import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import App from './App';
import ControlPanel from './controlpanel/ControlPanel';

const isControlPanel = window.location.pathname.replace(/\/+$/, '') === '/controlpanel';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {isControlPanel ? <ControlPanel /> : <App />}
  </StrictMode>
);
