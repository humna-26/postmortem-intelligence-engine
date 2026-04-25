import { useState, useEffect } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  LayoutDashboard, AlertTriangle, Server, Users, BarChart3,
  ChevronLeft, ChevronRight, Zap,
} from 'lucide-react';
import { useFetch } from '../hooks/useFetch';

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/incidents', label: 'Incidents', icon: AlertTriangle },
  { to: '/services', label: 'Services', icon: Server },
  { to: '/teams', label: 'Teams', icon: Users },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
];

export default function Layout() {
  const [collapsed, setCollapsed] = useState(false);
  const { data: summary } = useFetch('/analytics/summary', {}, []);

  const activeP1 = summary?.p1_total ? undefined : undefined; // use active-incidents count
  const { data: active } = useFetch('/analytics/active-incidents', {}, []);

  const p1Active = active ? active.filter((i) => i.severity === 'P1').length : 0;
  const p2Active = active ? active.filter((i) => i.severity === 'P2').length : 0;

  return (
    <div style={{ display: 'flex', minHeight: '100vh', backgroundColor: '#0f172a' }}>
      {/* Sidebar */}
      <aside
        style={{
          width: collapsed ? '64px' : '220px',
          minWidth: collapsed ? '64px' : '220px',
          backgroundColor: '#1e293b',
          borderRight: '1px solid #334155',
          display: 'flex',
          flexDirection: 'column',
          transition: 'width 0.2s ease, min-width 0.2s ease',
          position: 'sticky',
          top: 0,
          height: '100vh',
          overflow: 'hidden',
        }}
      >
        {/* Logo */}
        <div style={{
          padding: collapsed ? '20px 16px' : '20px',
          borderBottom: '1px solid #334155',
          display: 'flex',
          alignItems: 'center',
          gap: '10px',
          overflow: 'hidden',
        }}>
          <div style={{
            width: '32px', height: '32px', backgroundColor: '#ef4444',
            borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center',
            flexShrink: 0,
          }}>
            <Zap size={18} color="white" />
          </div>
          {!collapsed && (
            <span style={{ fontWeight: 700, fontSize: '16px', color: '#f1f5f9', whiteSpace: 'nowrap' }}>
              PostMortem
            </span>
          )}
        </div>

        {/* Navigation */}
        <nav style={{ flex: 1, padding: '12px 8px', overflowY: 'auto' }}>
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              style={({ isActive }) => ({
                display: 'flex',
                alignItems: 'center',
                gap: '10px',
                padding: collapsed ? '10px 16px' : '10px 12px',
                borderRadius: '8px',
                marginBottom: '4px',
                textDecoration: 'none',
                color: isActive ? '#f1f5f9' : '#94a3b8',
                backgroundColor: isActive ? '#334155' : 'transparent',
                transition: 'all 0.15s',
                overflow: 'hidden',
                whiteSpace: 'nowrap',
              })}
            >
              <Icon size={18} style={{ flexShrink: 0 }} />
              {!collapsed && <span style={{ fontSize: '14px', fontWeight: 500 }}>{label}</span>}
            </NavLink>
          ))}
        </nav>

        {/* Collapse button */}
        <button
          onClick={() => setCollapsed((c) => !c)}
          style={{
            margin: '12px 8px',
            padding: '8px',
            backgroundColor: '#334155',
            border: 'none',
            borderRadius: '8px',
            color: '#94a3b8',
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '6px',
          }}
        >
          {collapsed ? <ChevronRight size={16} /> : <><ChevronLeft size={16} /><span style={{ fontSize: '12px' }}>Collapse</span></>}
        </button>
      </aside>

      {/* Main content */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        {/* Topbar */}
        <header style={{
          backgroundColor: '#1e293b',
          borderBottom: '1px solid #334155',
          padding: '0 24px',
          height: '56px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          position: 'sticky',
          top: 0,
          zIndex: 10,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
            {p1Active > 0 && (
              <div style={{
                display: 'flex', alignItems: 'center', gap: '6px',
                backgroundColor: 'rgba(239,68,68,0.15)', border: '1px solid rgba(239,68,68,0.3)',
                borderRadius: '6px', padding: '4px 10px',
              }}>
                <span style={{ width: '8px', height: '8px', backgroundColor: '#ef4444', borderRadius: '50%', animation: 'pulse 2s infinite' }} />
                <span style={{ color: '#ef4444', fontSize: '13px', fontWeight: 600 }}>Active P1: {p1Active}</span>
              </div>
            )}
            {p2Active > 0 && (
              <div style={{
                display: 'flex', alignItems: 'center', gap: '6px',
                backgroundColor: 'rgba(249,115,22,0.15)', border: '1px solid rgba(249,115,22,0.3)',
                borderRadius: '6px', padding: '4px 10px',
              }}>
                <span style={{ width: '8px', height: '8px', backgroundColor: '#f97316', borderRadius: '50%' }} />
                <span style={{ color: '#f97316', fontSize: '13px', fontWeight: 600 }}>Active P2: {p2Active}</span>
              </div>
            )}
            {p1Active === 0 && p2Active === 0 && active !== null && (
              <div style={{
                display: 'flex', alignItems: 'center', gap: '6px',
                backgroundColor: 'rgba(34,197,94,0.15)', border: '1px solid rgba(34,197,94,0.3)',
                borderRadius: '6px', padding: '4px 10px',
              }}>
                <span style={{ width: '8px', height: '8px', backgroundColor: '#22c55e', borderRadius: '50%' }} />
                <span style={{ color: '#22c55e', fontSize: '13px', fontWeight: 500 }}>All clear</span>
              </div>
            )}
          </div>
          <div style={{ color: '#64748b', fontSize: '12px' }}>
            PostMortem Intelligence Engine
          </div>
        </header>

        {/* Page content */}
        <main style={{ flex: 1, overflowY: 'auto', padding: '24px' }}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
