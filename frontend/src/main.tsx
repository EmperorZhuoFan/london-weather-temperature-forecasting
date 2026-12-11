import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import { Monitoring } from './screens/Monitoring'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    {window.location.pathname === '/monitoring' ? <Monitoring /> : <App />}
  </React.StrictMode>,
)
