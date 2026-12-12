'use strict';
(() => {
  let connections = [], editing = null, rendered = null;
  const human = value => ({not_checked:'Not checked', awaiting_webhook:'Waiting for Benchling', missing_credentials:'Missing credentials', access_verified:'Access verified', invalid_credentials:'Credentials rejected', insufficient_permissions:'Insufficient permissions', installation_or_resource_unavailable:'Installation or resource unavailable', credentials_unreadable:'Credentials need replacement', invalid_credentials_or_setup:'Check credentials and setup', rate_limited:'Try again after rate limit', benchling_unreachable:'Benchling unreachable', hosting_not_configured:'Webhook URL not configured', wrong_endpoint:'Different endpoint reached', unreachable:'Unreachable', reachable:'Reachable'})[value] || value;
  const value = key => $('connection-' + key).value.trim();
  function clearChoice() {
    $('connectionAppChoice').hidden = true;
    $('connection-installation_id').replaceChildren(new Option('Choose the app you installed for REBeCA', ''));
    $('connection-installation_id').required = false;
  }
  function reset() {
    editing = null;
    $('connectionForm').reset();
    clearChoice();
    $('connectionError').textContent = '';
    $('connectionFormTitle').textContent = 'Connect Benchling';
    $('connectionSubmit').textContent = 'Connect Benchling';
    $('connectionCredentialsHelp').textContent = "Find these in the app's Benchling settings. Credentials are saved privately on this computer and never sent to application actions.";
    updateActions();
  }
  function open() {
    if (state.busy) return;
    reset();
    $('connectionDialog').showModal();
    $('connection-name').focus();
  }
  function edit(c) {
    if (state.busy) return;
    reset();
    editing = c.target;
    $('connection-name').value = editing.name;
    $('connection-base_url').value = editing.installation.base_url;
    $('connectionFormTitle').textContent = 'Edit connection';
    $('connectionSubmit').textContent = 'Save changes';
    $('connectionCredentialsHelp').textContent = 'Leave both credential fields blank to keep the saved values. Enter both to rotate credentials.';
    updateActions();
    $('connectionDialog').showModal();
    $('connection-name').focus();
  }
  function label(text, input) {
    const element = node('label', text);
    element.append(input);
    return element;
  }
  function settings(c) {
    const t = c.target, details = node('details');
    details.append(node('summary', 'Access and usage limits'));
    const form = node('form'), access = node('select'), ids = node('textarea'), limit = node('input');
    access.append(new Option('All users of this installation', 'all'), new Option('Specific Benchling users', 'selected'));
    access.value = t.user_ceiling === '*' ? 'all' : 'selected';
    ids.value = t.user_ceiling === '*' ? '' : t.user_ceiling.join(', ');
    ids.placeholder = 'Benchling user IDs, separated by commas';
    const userField = label('Allowed Benchling users', ids);
    const changeAccess = () => {userField.hidden = access.value === 'all'; ids.required = access.value !== 'all';};
    access.onchange = changeAccess;
    changeAccess();
    limit.type = 'number'; limit.min = '0'; limit.max = '100000'; limit.required = true; limit.value = t.event_allowance;
    form.append(label('Who can use deployed projects?', access), userField, label('Total action limit', limit), node('p', `${t.events_reserved} actions used; ${t.events_remaining} remaining. Each admitted project interaction uses one slot, including navigation and failed actions. Opening a Canvas, selecting a project and checking an exhausted limit use no slots. Restarting does not reset the limit. This is a safety limit, not a price or a cap on provider charges.`, 'muted'));
    const save = node('button', 'Save settings', 'secondary'); save.type = 'submit'; form.append(save);
    form.onsubmit = e => {e.preventDefault(); task(async () => {
      await api('/connections/' + encodeURIComponent(t.id) + '/settings', 'PATCH', {expected_version:t.version, users:access.value === 'all' ? '*' : ids.value.trim().split(/[\s,]+/).filter(Boolean), event_allowance:Number(limit.value)});
      await load(); notice('Connection settings saved. Project deployment access is reviewed separately.');
    });};
    details.append(form);
    return details;
  }
  function render() {
    const list = $('connectionList'); list.replaceChildren();
    if (!connections.length) list.append(node('p', 'No connections yet. Add a new connection to connect your Benchling app.', 'empty-data'));
    for (const c of connections) {
      const t = c.target, card = node('article', undefined, 'card connection-card');
      card.append(node('h2', t.name), node('p', t.installation.base_url), badge(c.ready ? 'Connected' : 'Waiting for Benchling', c.ready ? 'success' : ''));
      if (!c.ready) card.append(node('p', 'Set the webhook URL below in the Benchling Developer Console, then insert a new REBeCA workflows Canvas in a notebook. REBeCA will verify the delivery and detect the tenant automatically.', 'callout'));
      if (c.last_delivery?.status >= 400) card.append(node('p', 'Last delivery rejected: ' + c.last_delivery.message, 'callout'));
      if (c.diagnostic.message) card.append(node('p', c.diagnostic.message, 'callout'));
      if (c.webhook_url) {
        card.append(node('p', 'Benchling webhook URL'), node('code', c.webhook_url), node('p', 'Copy this complete URL exactly. It does not need to end in /webhook. Stable and Suffixed routing are both supported.', 'muted'));
        const copy = node('button', 'Copy webhook URL', 'secondary');
        copy.onclick = () => task(async () => {await navigator.clipboard.writeText(c.webhook_url); notice('Webhook URL copied. Paste it into the app settings in Benchling.');});
        card.append(copy);
      } else card.append(node('p', 'Start the local receiver with an ngrok HTTPS URL to obtain the webhook address.', 'callout'));
      if (!document.body.hasAttribute('data-external-session')) {
        const change = node('button', 'Edit name / credentials', 'secondary'); change.onclick = () => edit(c); card.append(change);
      }
      const diagnostics = node('details'); diagnostics.append(node('summary', 'Connection diagnostics'));
      const facts = node('dl', undefined, 'compute-facts');
      for (const [key, result] of [
        ['Credentials', c.credentials_configured ? 'Saved privately' : 'Missing'],
        ['Access result', human(c.diagnostic.code)],
        ['Access checked', c.checked ? new Date(c.checked * 1000).toLocaleString() : 'Never'],
        ['Webhook HTTPS', human(c.diagnostic.webhook || 'Not checked')],
        ['Last delivery attempt', c.last_delivery ? new Date(c.last_delivery.checked * 1000).toLocaleString() : 'None recorded'],
        ['Last receiver result', c.last_delivery ? `${c.last_delivery.status} · ${c.last_delivery.code}` : 'Not checked'],
        ['Receiver process', c.receiver], ['Dispatch worker process', c.ready ? c.worker : 'Waiting for first verified delivery'],
        ['Compute worker process', c.compute_worker],
        ['Signed Canvas webhook', c.signed_delivery_seen ? new Date(c.signed_delivery_seen * 1000).toLocaleString() : 'Waiting'],
        ['Canvas update', c.canvas_delivered ? new Date(c.canvas_delivered * 1000).toLocaleString() : 'Not yet delivered']
      ]) facts.append(node('dt', key), node('dd', result));
      const canvas = node('input'); canvas.placeholder = 'Optional disposable Canvas ID for a read check'; canvas.setAttribute('aria-label', 'Canvas ID for ' + t.name);
      const verify = node('button', 'Verify access and webhook', 'secondary');
      verify.onclick = () => task(async () => {await api('/connections/' + encodeURIComponent(t.id) + '/verify', 'POST', {canvas_id:canvas.value.trim() || null}); await load();});
      diagnostics.append(facts, canvas, verify);
      const technical = node('details'); technical.append(node('summary', 'Technical details'));
      const info = node('dl', undefined, 'compute-facts');
      for (const [key, result] of [['Connection ID', t.id], ['Tenant ID', t.installation.tenant_id || 'Detected from the first verified delivery'], ['Installation ID', t.installation.installation_id], ['App definition ID', t.installation.app_definition_id], ['Runtime app', t.modal_app]]) info.append(node('dt', key), node('dd', result));
      technical.append(info);
      card.append(diagnostics, settings(c), technical); list.append(card);
    }
    updateActions();
  }
  async function load(passive = false) {
    const external = document.body.hasAttribute('data-external-session');
    $('connectionSetup').hidden = external;
    $('connectionAdd').hidden = external;
    if (external && !window.rebecaTransport?.features?.runtimeConnections) {
      $('connectionList').replaceChildren(node('p', 'Managed connection provisioning is not available in this workspace.', 'callout'));
      return;
    }
    const data = await api('/connections');
    if (passive && (state.busy || document.querySelector('#connectionList details[open]'))) return;
    const fingerprint = JSON.stringify(data.connections.map(c => ({...c, target:{...c.target, observations:undefined}})));
    connections = data.connections;
    if (fingerprint !== rendered) {rendered = fingerprint; render();}
  }
  $('connectionForm').onsubmit = e => {e.preventDefault(); task(async () => {
    $('connectionError').textContent = '';
    try {
      const data = {name:value('name')}, client = value('client_id'), secret = value('client_secret');
      if (client || secret) {data.client_id = client; data.client_secret = secret;}
      const wasEditing = !!editing;
      let response;
      if (editing) {
        data.expected_version = editing.version;
        response = await api('/connections/' + encodeURIComponent(editing.id), 'PATCH', data);
      } else {
        data.base_url = value('base_url');
        if (value('installation_id')) data.installation_id = value('installation_id');
        response = await api('/connections', 'POST', data);
      }
      if (response.needs_selection) {
        clearChoice();
        for (const app of response.installations) $('connection-installation_id').append(new Option(app.name, app.installation_id));
        $('connectionAppChoice').hidden = false; $('connection-installation_id').required = true;
        $('connection-installation_id').focus();
        return;
      }
      $('connectionDialog').close(); reset(); await load(); notice(wasEditing ? 'Connection updated.' : 'App found. Copy its webhook URL into Benchling, then insert a new REBeCA workflows Canvas.');
    } catch (error) {
      $('connectionError').textContent = error.message;
    }
  });};
  for (const key of ['base_url', 'client_id', 'client_secret']) $('connection-' + key).addEventListener('input', clearChoice);
  $('connectionAdd').onclick = open;
  $('closeConnection').onclick = $('connectionCancel').onclick = () => {
    if (!state.busy) $('connectionDialog').close();
  };
  $('connectionDialog').addEventListener('cancel', e => {if (state.busy) e.preventDefault();});
  $('connectionDialog').addEventListener('close', reset);
  $('connectionRefresh').onclick = () => task(load);
  function updateActions() {
    $('connection-base_url').readOnly = !!editing;
    $('connection-client_id').required = !editing;
    $('connection-client_secret').required = !editing;
    document.querySelectorAll('#connectionList button, #connectionList input, #connectionList select, #connectionList textarea').forEach(e => {e.disabled = state.busy;});
  }
  setInterval(() => {
    if (!$('connectionsView').hidden && !state.busy && connections.some(c => !c.ready) && !document.querySelector('#connectionList details[open]')) load(true).catch(() => {});
  }, 5000);
  window.rebecaConnections = {load, updateActions, clear(){connections=[];editing=null;rendered=null;$('connectionList').replaceChildren();}};
})();
