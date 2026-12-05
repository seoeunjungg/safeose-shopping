import {useEffect, useState} from 'react';

type System = {
  auth: string; database: string; balanced: boolean; catalog: string; interpreter: string;
  replicas: {id: string; healthy: boolean}[];
};

export function SystemPanel() {
  const [system, setSystem] = useState<System | null>(null);
  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const response = await fetch('/api/system');
        if (!response.ok) throw Error();
        const data = await response.json();
        if (active) setSystem(data);
      } catch {if (active) setSystem(null);}
    }
    void refresh();
    const timer = setInterval(refresh, 5000);
    return () => {active = false; clearInterval(timer);};
  }, []);

  return <aside className="system">
    <h2>Task continuity</h2>
    <div className="topology">
      <div>Buyer client <span>NLIP + access token</span></div><i>↓</i>
      <div>{!system ? 'Checking connection…' : system.balanced ? 'Load balancer' : 'Direct connection'}</div><i>↓</i>
      <div className="replica-pair">
        {system?.replicas.length ? system.replicas.map(replica => <div key={replica.id}>
          <span className={'dot ' + (replica.healthy ? 'active' : 'offline')}></span>
          <b>Replica {replica.id}</b><small>{replica.healthy ? 'Available' : 'Unavailable'}</small>
        </div>) : <span className="hint">Replica status unavailable</span>}
      </div><i>↓</i><div>Shared {system?.database || 'database'}<span>Tasks, offers, policies, orders</span></div>
    </div>
  </aside>;
}
