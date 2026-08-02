import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import './index.css'
import App from './App.jsx'

// Applied here, before the first paint, so a returning visitor who chose
// dark doesn't see a flash of the light default while React mounts and
// ThemeToggle's own effect catches up.
if (localStorage.getItem('index-copilot:theme') === 'dark') {
  document.documentElement.setAttribute('data-theme', 'dark')
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
)
