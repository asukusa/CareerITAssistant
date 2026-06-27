// ========== CONFIG ==========
const API_BASE = '';
const WS_BASE = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`;

// ========== STATE ==========
let state = {
  token: localStorage.getItem('token'),
  user: JSON.parse(localStorage.getItem('user') || 'null'),
  profile: null,
  ws: null,
  vacancies: []
};

// ========== UI UTILS ==========
function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  toast.style.padding = '12px 20px';
  toast.style.background = type === 'error' ? '#ef4444' : 'var(--accent-gradient)';
  toast.style.color = 'white';
  toast.style.borderRadius = 'var(--radius-md)';
  toast.style.marginBottom = '10px';
  toast.style.boxShadow = 'var(--shadow-md)';
  toast.style.animation = 'fadeInUp 0.3s ease';
  
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    setTimeout(() => toast.remove(), 300);
  }, 3000);
}

// ========== ROUTER MODULE ==========
function showScreen(name) {
  document.getElementById('auth-screen').style.display = name === 'auth' ? 'flex' : 'none';
  document.getElementById('dashboard-screen').style.display = name === 'dashboard' ? 'block' : 'none';
  
  if (name === 'dashboard') {
    if (state.user) {
      const avatarElements = [document.getElementById('nav-user-avatar'), document.getElementById('header-user-avatar')];
      avatarElements.forEach(el => {
        if (el) el.textContent = state.user.username.charAt(0).toUpperCase();
      });
      const nameEl = document.getElementById('header-username');
      if (nameEl) nameEl.textContent = state.user.username;
    }
    loadProfile();
    connectWebSocket();
  } else {
    if (state.ws) {
      state.ws.close();
      state.ws = null;
    }
  }
}

async function fetchWithAuth(url, options = {}) {
  const headers = { ...options.headers };
  if (state.token) {
    headers['Authorization'] = `Bearer ${state.token}`;
  }
  
  const response = await fetch(url, { ...options, headers });
  
  if (response.status === 401) {
    logout();
    throw new Error('Unauthorized');
  }
  return response;
}

// ========== AUTH MODULE ==========
function switchAuthTab(tab) {
  document.querySelectorAll('.auth-tab').forEach(el => el.classList.remove('active'));
  document.querySelector(`.auth-tab[data-tab="${tab}"]`).classList.add('active');
  
  document.querySelectorAll('.auth-form').forEach(el => el.classList.remove('active'));
  document.getElementById(`${tab}-form`).classList.add('active');
}

async function handleRegister(e) {
  e.preventDefault();
  const username = document.getElementById('reg-username').value;
  const password = document.getElementById('reg-password').value;
  const errorEl = document.getElementById('register-error');
  
  try {
    const res = await fetch(`${API_BASE}/api/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    });
    
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Ошибка регистрации');
    
    state.token = data.access_token;
    state.user = data.user;
    localStorage.setItem('token', state.token);
    localStorage.setItem('user', JSON.stringify(state.user));
    
    showScreen('dashboard');
  } catch (err) {
    errorEl.textContent = err.message;
  }
}

async function handleLogin(e) {
  e.preventDefault();
  const username = document.getElementById('login-username').value;
  const password = document.getElementById('login-password').value;
  const errorEl = document.getElementById('login-error');
  
  try {
    const res = await fetch(`${API_BASE}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    });
    
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Ошибка входа');
    
    state.token = data.access_token;
    state.user = data.user;
    localStorage.setItem('token', state.token);
    localStorage.setItem('user', JSON.stringify(state.user));
    
    showScreen('dashboard');
  } catch (err) {
    errorEl.textContent = err.message;
  }
}

function logout() {
  state.token = null;
  state.user = null;
  localStorage.removeItem('token');
  localStorage.removeItem('user');
  showScreen('auth');
}

// ========== PROFILE MODULE ==========
async function loadProfile() {
  try {
    const res = await fetchWithAuth(`${API_BASE}/api/profile/`);
    const profile = await res.json();
    renderProfile(profile);
  } catch (err) {
    console.error('Failed to load profile', err);
  }
}

function renderProfile(profile) {
  state.profile = profile;
  
  const nameEl = document.getElementById('profile-name');
  const titleEl = document.getElementById('profile-title');
  const stackEl = document.getElementById('profile-stack');
  const expEl = document.getElementById('profile-experience');
  const skillsEl = document.getElementById('profile-skills');
  
  if (!profile || (!profile.candidate_summary && !profile.user_description && !profile.resume_text)) {
    nameEl.textContent = 'Профиль не заполнен';
    titleEl.textContent = 'Загрузите резюме для анализа';
    return;
  }
  
  // Set name/title
  if (profile.candidate_summary) {
    // Attempt to extract title/name from summary loosely
    nameEl.textContent = state.user ? state.user.username : 'Пользователь';
    titleEl.textContent = profile.candidate_summary.substring(0, 60) + '...';
  } else {
    nameEl.textContent = state.user ? state.user.username : 'Пользователь';
    titleEl.textContent = 'Профиль в процессе заполнения';
  }
  
  // Render Stack
  if (profile.main_tech_stack && profile.main_tech_stack.length > 0) {
    stackEl.innerHTML = profile.main_tech_stack.map(tech => `<span class="tag">${tech}</span>`).join('');
  } else {
    stackEl.innerHTML = '<span class="tag tag-muted">Не указан</span>';
  }
  
  // Render Experience
  if (profile.experience_years !== null && profile.experience_years !== undefined) {
    expEl.innerHTML = `
      <div class="experience-item">
        <svg class="experience-icon" viewBox="0 0 16 16" fill="currentColor"><circle cx="8" cy="8" r="3"/></svg>
        <span>${profile.experience_years} лет опыта</span>
      </div>`;
  } else {
    expEl.innerHTML = `
      <div class="experience-item">
        <svg class="experience-icon" viewBox="0 0 16 16" fill="currentColor"><circle cx="8" cy="8" r="3"/></svg>
        <span class="text-muted">Нет данных</span>
      </div>`;
  }
  
  // Render Skills
  if (profile.top_skills && profile.top_skills.length > 0) {
    skillsEl.innerHTML = profile.top_skills.map(skill => `<span class="tag">${skill}</span>`).join('');
  } else {
    skillsEl.innerHTML = '<span class="tag tag-muted">Не указаны</span>';
  }
}

function handleUpdateProfile() {
  const modal = document.getElementById('profile-modal');
  const descInput = document.getElementById('profile-description');
  
  if (state.profile && state.profile.user_description) {
    descInput.value = state.profile.user_description;
  } else {
    descInput.value = '';
  }
  
  modal.style.display = 'flex';
}

function closeProfileModal(e) {
  if (e) e.stopPropagation();
  document.getElementById('profile-modal').style.display = 'none';
}

async function submitProfileUpdate() {
  const user_description = document.getElementById('profile-description').value;
  
  try {
    const res = await fetchWithAuth(`${API_BASE}/api/profile/`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_description })
    });
    
    if (!res.ok) throw new Error('Ошибка обновления');
    
    const profile = await res.json();
    renderProfile(profile);
    closeProfileModal();
    showToast('Профиль обновлен', 'success');
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function handleFileUpload(event) {
  const file = event.target.files[0];
  if (!file) return;
  
  if (!file.name.toLowerCase().endsWith('.pdf')) {
    showToast('Пожалуйста, загрузите файл в формате PDF', 'error');
    return;
  }
  
  const formData = new FormData();
  formData.append('file', file);
  
  showToast('Резюме загружается и анализируется ИИ...', 'info');
  appendMessage('user', `(Загружен файл: ${file.name}) Анализ резюме...`);
  showTypingIndicator(true);
  
  try {
    const res = await fetchWithAuth(`${API_BASE}/api/profile/upload-resume`, {
      method: 'POST',
      body: formData
    });
    
    if (!res.ok) throw new Error('Ошибка обработки резюме');
    
    const profile = await res.json();
    renderProfile(profile);
    showTypingIndicator(false);
    appendMessage('agent', 'Резюме успешно проанализировано. Профиль обновлен. Чем я могу помочь в поиске работы?');
    showToast('Резюме успешно обработано', 'success');
  } catch (err) {
    showTypingIndicator(false);
    showToast(err.message, 'error');
    appendMessage('agent', 'Произошла ошибка при анализе резюме.');
  }
  
  // Clear input
  event.target.value = '';
}

// ========== CHAT MODULE ==========
function connectWebSocket() {
  if (state.ws) return;
  
  const wsUrl = `${WS_BASE}/api/chat/ws?token=${state.token}`;
  state.ws = new WebSocket(wsUrl);
  
  state.ws.onopen = () => {
    console.log('WebSocket connected');
  };
  
  state.ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      handleWebSocketMessage(msg);
    } catch (e) {
      console.error('Failed to parse WS message', e);
    }
  };
  
  state.ws.onclose = () => {
    console.log('WebSocket disconnected, reconnecting...');
    state.ws = null;
    if (state.token) {
      setTimeout(connectWebSocket, 3000);
    }
  };
  
  state.ws.onerror = (err) => {
    console.error('WebSocket error', err);
  };
}

function handleWebSocketMessage(msg) {
  switch (msg.type) {
    case 'message':
      if (msg.content) appendMessage(msg.role, msg.content);
      break;
    case 'vacancies':
      if (msg.vacancies) renderVacancies(msg.vacancies);
      break;
    case 'typing':
      showTypingIndicator(msg.status);
      break;
    case 'profile_update':
      if (msg.profile) renderProfile(msg.profile);
      break;
    case 'error':
      showToast(msg.message, 'error');
      break;
  }
}

function sendMessage() {
  const input = document.getElementById('chat-input');
  const text = input.value.trim();
  
  if (!text || !state.ws || state.ws.readyState !== WebSocket.OPEN) return;
  
  appendMessage('user', text);
  state.ws.send(JSON.stringify({ content: text }));
  input.value = '';
}

function appendMessage(role, content) {
  const chatMessages = document.getElementById('chat-messages');
  const isUser = role === 'user';
  
  const wrapper = document.createElement('div');
  wrapper.className = `message message-${isUser ? 'user' : 'agent'} fade-in-up`;
  
  const time = new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
  
  if (isUser) {
    wrapper.innerHTML = `
      <div class="message-bubble">
        <div class="message-content">${escapeHTML(content)}</div>
        <div class="message-time">${time}</div>
      </div>
    `;
  } else {
    // Format markdown roughly
    const formattedContent = formatMessageText(content);
    wrapper.innerHTML = `
      <div class="message-avatar">
        <svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/></svg>
      </div>
      <div class="message-bubble">
        <div class="message-content">${formattedContent}</div>
        <div class="message-time">${time}</div>
      </div>
    `;
  }
  
  chatMessages.appendChild(wrapper);
  scrollToBottom();
}

function showTypingIndicator(show) {
  const indicator = document.getElementById('typing-indicator');
  if (show) {
    indicator.style.display = 'flex';
    scrollToBottom();
  } else {
    indicator.style.display = 'none';
  }
}

function scrollToBottom() {
  const chatMessages = document.getElementById('chat-messages');
  // Small delay to allow DOM render
  setTimeout(() => {
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }, 50);
}

// ========== VACANCY MODULE ==========
function renderVacancies(cards) {
  state.vacancies = cards;
  const container = document.getElementById('vacancy-cards');
  
  if (!cards || cards.length === 0) {
    container.innerHTML = `
      <div class="vacancy-empty" id="vacancy-empty">
        <p class="vacancy-empty-text">Вакансии не найдены</p>
      </div>
    `;
    return;
  }
  
  container.innerHTML = cards.map((card, idx) => `
    <div class="vacancy-card slide-in-right" style="animation-delay: ${idx * 0.1}s; min-width: 380px; max-width: 420px; background: var(--glass-bg); border-left: 3px solid var(--accent-blue); padding: 20px; border-radius: var(--radius-lg); flex-shrink: 0; box-shadow: var(--shadow-sm); display: flex; flex-direction: column;">
      <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px; gap: 12px;">
        <h3 style="margin: 0; font-size: 1.1em; line-height: 1.3;">${escapeHTML(card.title)}</h3>
        <button class="btn btn-primary" style="padding: 6px; border-radius: 6px; flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px;" onclick="showToast('Это фиктивная кнопка. Ссылка недоступна.', 'info')" title="Перейти к вакансии">
          <svg viewBox="0 0 20 20" fill="currentColor" width="16" height="16"><path d="M11 3a1 1 0 100 2h2.586l-6.293 6.293a1 1 0 101.414 1.414L15 6.414V9a1 1 0 102 0V4a1 1 0 00-1-1h-5z"/><path d="M5 5a2 2 0 00-2 2v8a2 2 0 002 2h8a2 2 0 002-2v-3a1 1 0 10-2 0v3H5V7h3a1 1 0 000-2H5z"/></svg>
        </button>
      </div>
      <div style="color: var(--text-secondary); font-size: 0.9em; margin-bottom: 12px; display: flex; flex-direction: column; gap: 4px;">
        ${card.company ? `<span>🏢 ${escapeHTML(card.company)}</span>` : ''}
        ${card.city ? `<span>📍 ${escapeHTML(card.city)}</span>` : ''}
        ${card.salary_min || card.salary_max ? `<span>💰 ${card.salary_min || '...'} - ${card.salary_max || '...'}</span>` : ''}
      </div>
      
      ${card.tech_stack && card.tech_stack.length > 0 ? `
        <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 16px;">
          ${card.tech_stack.map(t => `<span class="tag">${escapeHTML(t)}</span>`).join('')}
        </div>
      ` : ''}
      
      ${card.ai_explanation ? `
        <div style="background: rgba(52, 211, 153, 0.05); padding: 12px; border-radius: var(--radius-sm); margin-bottom: 10px; border: 1px solid rgba(52, 211, 153, 0.1);">
          <strong style="color: var(--accent-green); font-size: 0.85em; display: block; margin-bottom: 4px;">ПОЯСНЕНИЕ ИИ</strong>
          <div style="font-size: 0.9em; max-height: 120px; overflow-y: auto; padding-right: 4px;">${escapeHTML(card.ai_explanation)}</div>
        </div>
      ` : ''}
      
      ${card.expert_advice ? `
        <div style="background: rgba(99, 132, 255, 0.05); padding: 12px; border-radius: var(--radius-sm); margin-bottom: 14px; border: 1px solid rgba(99, 132, 255, 0.1);">
          <strong style="color: var(--accent-blue); font-size: 0.85em; display: block; margin-bottom: 4px;">ЭКСПЕРТНЫЙ СОВЕТ</strong>
          <div style="font-size: 0.9em; max-height: 120px; overflow-y: auto; padding-right: 4px;">${escapeHTML(card.expert_advice)}</div>
        </div>
      ` : ''}

    </div>
  `).join('');
}

function scrollVacancies(direction) {
  const container = document.getElementById('vacancy-cards');
  const amount = 400 * direction;
  container.scrollBy({ left: amount, behavior: 'smooth' });
}

// ========== UTILS ==========
function escapeHTML(str) {
  if (!str) return '';
  return str.replace(/[&<>'"]/g, 
    tag => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      "'": '&#39;',
      '"': '&quot;'
    }[tag] || tag)
  );
}

function formatMessageText(text) {
  if (!text) return '';
  // Very basic markdown formatting
  return text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    .replace(/\n/g, '<br>');
}

// ========== INIT ==========
document.addEventListener('DOMContentLoaded', async () => {
  // Set initial time
  document.getElementById('welcome-time').textContent = new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
  
  // Setup Chat Input Enter Key
  const chatInput = document.getElementById('chat-input');
  if (chatInput) {
    chatInput.addEventListener('keypress', (e) => {
      if (e.key === 'Enter') sendMessage();
    });
  }
  
  // Basic Nav Tabs logic
  document.querySelectorAll('.header-nav-btn').forEach(btn => {
    btn.addEventListener('click', (e) => {
      document.querySelectorAll('.header-nav-btn').forEach(b => b.classList.remove('active'));
      e.currentTarget.classList.add('active');
    });
  });
  
  // Init App State
  if (state.token) {
    try {
      const res = await fetchWithAuth(`${API_BASE}/api/auth/me`);
      if (res.ok) {
        showScreen('dashboard');
      } else {
        throw new Error('Invalid token');
      }
    } catch {
      logout();
    }
  } else {
    showScreen('auth');
  }
});
