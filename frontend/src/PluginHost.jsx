import React, {useState} from 'react';
import {plugins} from './plugins/index.js';

// Keeps a crashing plugin from taking down the rest of the app.
class Boundary extends React.Component {
  constructor(props) { super(props); this.state = {error: null}; }
  static getDerivedStateFromError(error) { return {error}; }
  render() {
    if (this.state.error) return <div role="alert" className="error">Plugin “{this.props.name}” crashed: {this.state.error.message}</div>;
    return this.props.children;
  }
}

export default function PluginHost({api, houseId, forecast}) {
  const [active, setActive] = useState(plugins[0]?.id || null);
  if (!plugins.length) return <section className="panel"><h2>Plugins</h2><p>No plugins installed. Add a folder under <code>frontend/src/plugins/</code>; see PLUGINS.md.</p></section>;
  const plugin = plugins.find(p => p.id === active) || plugins[0];
  const Component = plugin.Component;
  return <>
    <section className="panel" aria-labelledby="plugin-list-heading">
      <h2 id="plugin-list-heading">Installed plugins</h2>
      <div className="inline" role="group" aria-label="Choose a plugin">
        {plugins.map(p => <button key={p.id} className={p.id === plugin.id ? 'primary' : 'secondary'} aria-pressed={p.id === plugin.id} onClick={() => setActive(p.id)}>{p.name}</button>)}
      </div>
      {plugin.description && <p className="muted">{plugin.description}</p>}
    </section>
    <Boundary key={plugin.id} name={plugin.name}><Component api={api} houseId={houseId} forecast={forecast}/></Boundary>
  </>;
}
