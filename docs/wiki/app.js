const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

function showPage() {
  const id = location.hash.slice(1);
  const page = $$('main section').find(s => s.id === id) || $('main section');
  $$('main section').forEach(s => s.classList.toggle('active', s === page));
  $$('nav a').forEach(a => a.classList.toggle('active', a.hash === `#${page.id}`));
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', showPage);
showPage();

$$('[data-flow]').forEach(el => {
  el.className = 'flow';
  el.dataset.flow.split('|').forEach((step, i) => {
    if (i) el.insertAdjacentHTML('beforeend', '<span>→</span>');
    el.appendChild(document.createElement('div')).textContent = step;
  });
});

function drawArchitecture() {
  // id: [x, y, label]; boxes are 170 x 44
  const nodes = {
    user: [10, 160, 'User / traffic'], api: [240, 160, 'FastAPI backend'],
    openai: [240, 20, 'OpenAI GPT-4o'], mongo: [240, 300, 'MongoDB'],
    prom: [500, 20, 'Prometheus'], otel: [500, 100, 'OTel Collector'],
    alloy: [500, 180, 'Alloy'], langfuse: [500, 270, 'Langfuse'],
    tempo: [700, 100, 'Tempo'], loki: [700, 180, 'Loki'], grafana: [900, 140, 'Grafana'],
  };
  // Alloy reads container logs; Prometheus pulls metrics from the backend.
  const edges = [
    ['user', 'api'], ['api', 'openai'], ['api', 'mongo'], ['api', 'prom'], ['api', 'otel'],
    ['api', 'alloy'], ['api', 'langfuse'], ['otel', 'tempo'], ['alloy', 'loki'],
    ['prom', 'grafana'], ['tempo', 'grafana'], ['loki', 'grafana'], ['langfuse', 'grafana'],
  ];
  const anchor = (from, to) => {
    const [x, y] = nodes[from], [tx, ty] = nodes[to];
    if (x === tx) return [x + 85, ty > y ? y + 44 : y];
    return [tx > x ? x + 170 : x, y + 22];
  };
  // These two skip a column, so go around the Tempo and Loki boxes.
  const detours = { prom: 'H880 L985,140', langfuse: 'H880 L985,184' };
  const lines = edges.map(([a, b]) => {
    const end = b === 'grafana' && detours[a] || `L${anchor(b, a)}`;
    return `<path class="edge" d="M${anchor(a, b)} ${end}"/>`;
  }).join('');
  const boxes = Object.values(nodes).map(([x, y, label]) =>
    `<rect x="${x}" y="${y}" width="170" height="44" rx="8"/><text x="${x + 85}" y="${y + 23}">${label}</text>`).join('');
  $('#arch').innerHTML = `<svg viewBox="0 0 1080 360" role="img" aria-label="Data flow between the services">
    <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
    <path d="M0 0L10 5L0 10z"/></marker></defs>${lines}${boxes}</svg>`;
}
drawArchitecture();

function calculator(id, render) {
  const el = $(id);
  const update = () => render(
    Object.fromEntries($$('[name]', el).map(i => [i.name, i.value])), $('output', el), el);
  el.addEventListener('input', update);
  update();
}

calculator('#budget-calc', ({ slo, rpd }, out) => {
  const budget = 1 - slo / 100;
  if (!(budget > 0 && budget < 1 && rpd > 0)) {
    out.textContent = 'Enter an SLO between 0 and 100 and a positive request count.';
    return;
  }
  const minutes = Math.round(budget * 30 * 24 * 60);
  out.textContent = `Budget ${(budget * 100).toFixed(3)}% = about ${Math.round(rpd * 30 * budget).toLocaleString('en')} `
    + `failed requests in 30 days, or ${Math.floor(minutes / 60)}h ${minutes % 60}m of full outage.`;
});

calculator('#burn-calc', ({ errors }, out, el) => {
  const burn = errors / 0.5;
  const days = burn > 0 ? 30 / burn : Infinity;
  const verdict = burn > 14.4 ? 'fast burn: page' : burn > 6 ? 'slow burn: ticket'
    : burn > 1 ? 'over budget pace, no alert yet' : 'within budget';
  const lasts = burn > 0 ? `budget lasts ${days.toFixed(1)} days` : 'budget untouched';
  out.textContent = `Error ratio ${Number(errors).toFixed(1)}% with a 99.5% SLO = ${burn.toFixed(1)}x, ${lasts} (${verdict}).`;

  const x = day => 40 + day * 20;
  const end = Math.min(days, 30);
  const remaining = Math.max(0, 1 - end * burn / 30);
  const color = burn > 14.4 ? '#e5484d' : burn > 6 ? '#e0a100' : '#1f9d55';
  $('.chart', el).innerHTML = `<svg viewBox="0 0 660 200" role="img" aria-label="Error budget remaining over 30 days">
    <path d="M40 10V170H640" stroke="#888" fill="none"/>
    <path d="M40 10L640 170" stroke="#888" stroke-dasharray="5" fill="none"/>
    <path d="M40 10L${x(end)} ${170 - remaining * 160}" stroke="${color}" stroke-width="3" fill="none"/>
    <text x="4" y="16">100%</text><text x="16" y="172">0%</text>
    <text x="40" y="190">day 0</text><text x="600" y="190">day 30</text>
    <text x="480" y="110">dashed = exactly 1x</text></svg>`;
});

calculator('#cost-calc', ({ model, input, output, daily }, out) => {
  const [inPrice, outPrice] = model.split(',').map(Number);
  const one = (input * inPrice + output * outPrice) / 1e6;
  out.textContent = `$${one.toFixed(5)} per invoice, $${(one * daily).toFixed(2)} per day, $${(one * daily * 30).toFixed(2)} per 30 days.`;
});

const zoom = $('#zoom');
$$('figure img').forEach(img => img.addEventListener('click', () => {
  const big = $('img', zoom);
  big.src = img.src;
  big.alt = img.alt;
  zoom.showModal();
}));
zoom.addEventListener('click', () => zoom.close());
