const API_URL = localStorage.getItem('api_url') || 'http://localhost:8000';
let token = localStorage.getItem('token') || null;

const els = {
  username: document.getElementById('username'),
  password: document.getElementById('password'),
  btnLogin: document.getElementById('btn-login'),
  loginStatus: document.getElementById('login-status'),
  votacoesList: document.getElementById('votacoes-list'),
  btnRecarregar: document.getElementById('btn-recarregar'),
};

function setStatus(el, msg, ok = true) {
  el.textContent = msg;
  el.className = ok ? 'status success' : 'status error';
}

async function login() {
  try {
    const body = new URLSearchParams();
    body.append('username', els.username.value.trim());
    body.append('password', els.password.value.trim());
    const res = await fetch(`${API_URL}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
    });
    if (!res.ok) throw new Error('Credenciais inválidas');
    const data = await res.json();
    token = data.access_token;
    localStorage.setItem('token', token);
    setStatus(els.loginStatus, 'Autenticado com sucesso');
    loadVotacoes();
  } catch (err) {
    setStatus(els.loginStatus, err.message || 'Erro no login', false);
  }
}

async function loadVotacoes() {
  els.votacoesList.innerHTML = 'Carregando...';
  try {
    const res = await fetch(`${API_URL}/votacoes`);
    if (!res.ok) throw new Error('Erro ao listar votações');
    const data = await res.json();
    renderVotacoes(data);
  } catch (err) {
    els.votacoesList.innerHTML = `<p class="error">${err.message}</p>`;
  }
}

function renderVotacoes(lista) {
  els.votacoesList.innerHTML = '';
  if (!lista.length) {
    els.votacoesList.innerHTML = '<p>Nenhuma votação cadastrada.</p>';
    return;
  }
  const tpl = document.getElementById('votacao-template');
  lista.forEach((v) => {
    const node = tpl.content.cloneNode(true);
    node.querySelector('.titulo').textContent = v.titulo;
    node.querySelector('.descricao').textContent = v.descricao || '';
    node.querySelector('.meta').textContent = `${v.tipo.toUpperCase()} · ${v.modo.toUpperCase()} · status: ${v.status}`;
    node.querySelector('.status-badge').textContent = v.status;
    const opcoesDiv = node.querySelector('.opcoes');
    v.opcoes.forEach((op) => {
      const btn = document.createElement('button');
      btn.className = 'opcao-btn';
      btn.textContent = op.texto;
      btn.onclick = () => votar(v.id, op.id);
      opcoesDiv.appendChild(btn);
    });
    els.votacoesList.appendChild(node);
  });
}

async function votar(votacaoId, opcaoId) {
  if (!token) {
    alert('Faça login antes de votar.');
    return;
  }
  const titularContexto = prompt('Se você é procurador, informe o ID do titular (ou deixe vazio se titular).');
  try {
    const res = await fetch(`${API_URL}/votacoes/${votacaoId}/votar`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ opcao_id: opcaoId, titular_contexto_id: titularContexto || null }),
    });
    if (!res.ok) {
      const errText = await res.text();
      throw new Error(errText || 'Falha ao votar');
    }
    const data = await res.json();
    alert(data.queued ? 'Voto enfileirado com sucesso.' : 'Voto registrado com sucesso.');
    loadVotacoes();
  } catch (err) {
    alert(err.message || 'Erro ao votar');
  }
}

els.btnLogin.addEventListener('click', login);
els.btnRecarregar.addEventListener('click', loadVotacoes);

// Auto-carrega se já há token
if (token) {
  setStatus(els.loginStatus, 'Token existente em cache');
  loadVotacoes();
}
