import { useState } from 'react';
import { BarChart3, DollarSign, Menu, Plane, SlidersHorizontal } from 'lucide-react';
import PricePrediction from './components/PricePrediction';
import './App.css';
import './components/Header.css';
import './components/Sidebar.css';

const apiDocs = process.env.NODE_ENV === 'development' ? 'http://127.0.0.1:8000/docs' : '/docs';

const sections = [
  { id: 'estimate', label: 'Price Prediction', icon: DollarSign },
  { id: 'history', label: 'Observed Fares', icon: BarChart3 },
  { id: 'simulation', label: 'Price Simulator', icon: SlidersHorizontal },
];

export default function App() {
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth > 1024);
  const [active, setActive] = useState('estimate');

  return (
    <div className="app">
      <header className="header">
        <div className="header-content">
          <div className="header-left">
            <button
              className="btn-icon"
              aria-label="Toggle navigation"
              aria-controls="sidebar"
              aria-expanded={sidebarOpen}
              onClick={() => setSidebarOpen(!sidebarOpen)}
            >
              <Menu size={20} />
            </button>
            <div className="logo">
              <Plane className="logo-icon" size={28} aria-hidden="true" />
              <span className="logo-title">Airlinify</span>
            </div>
          </div>
          <a className="api-link" href={apiDocs}>API docs</a>
        </div>
      </header>
      <div className="app-container">
        <aside id="sidebar" className={`sidebar ${sidebarOpen ? 'open' : 'closed'}`} inert={sidebarOpen ? undefined : ''}>
          <nav className="sidebar-nav" aria-label="Dashboard sections">
            <ul className="nav-list">
              {sections.map(({ id, label, icon: Icon }) => (
                <li key={id}>
                  <a
                    className={`nav-item ${id === active ? 'active' : ''}`}
                    href={`#${id}`}
                    aria-current={id === active ? 'location' : undefined}
                    onClick={() => {
                      setActive(id);
                      if (window.innerWidth <= 1024) setSidebarOpen(false);
                    }}
                  >
                    <Icon size={20} className="nav-icon" aria-hidden="true" />
                    <span className="nav-label">{label}</span>
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </aside>
        <main className={`main-content ${sidebarOpen ? '' : 'sidebar-closed'}`}>
          <div className="content-wrapper">
            <PricePrediction />
          </div>
        </main>
      </div>
    </div>
  );
}
